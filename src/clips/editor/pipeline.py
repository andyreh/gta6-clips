"""Redaktion (M6): Vorfilter (Haiku) → Bildprüfung (Haiku) → Chefredakteur (Sonnet, mit Bildern) → Prüfung im Code → Render-Auftrag."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime

import httpx

from clips.core import costs, jobs
from clips.core.audit import audit
from clips.core.config import ROOT, Config
from clips.editor import media as cmedia
from clips.editor.llm import LLM, BudgetExceeded
from clips.editor.schema import (CHIEF_SCHEMA, PREFILTER_SCHEMA, RISKS, VISUAL_SCHEMA, ChiefDecision, Prefilter,
                                 VisualCheck)
from clips.rights.registry import check
from clips.rights.rules import LANGUAGES, TARGET_PLATFORMS, Decision
from clips.signals import asr

RENDER_JOB = "render.candidate"
PROMPTS = ROOT / "prompts"


def _prompt(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


def _set(conn: sqlite3.Connection, cid: int, status: str, reason: str | None = None, **cols) -> None:
    sets = ", ".join(f"{k} = ?" for k in cols)
    conn.execute(f"UPDATE candidates SET status = ?, reject_reason = ?{', ' + sets if sets else ''} WHERE id = ?",
                 (status, reason, *cols.values(), cid))
    audit(conn, "editor", f"editor.{status}", f"candidate:{cid}", status, reason or "")


def permitted(conn: sqlite3.Connection, cfg: Config, stream: sqlite3.Row, recorded_at: datetime) -> dict[tuple[str, str], Decision]:
    """Alle erlaubten (Zielplattform, Sprache)-Paare für diesen Moment."""
    out = {}
    for target in TARGET_PLATFORMS:
        for lang in LANGUAGES:
            d = check(conn, stream["streamer_id"], stream["platform"], target, lang, recorded_at,
                      stream["ingest_mode"], allow_recorder=cfg.ingest.allow_recorder, log=False)
            if d.allowed:
                out[(target, lang)] = d
    return out


def is_gta(stream: sqlite3.Row) -> bool:
    """Release-Regel (kein Leak-Material) gilt für GTA-6-Inhalte; Kampagnen-Footage anderer Inhalte ist davon frei."""
    return (stream["game"] or "Grand Theft Auto VI").lower().startswith("grand theft auto vi")


def campaign_brief(conn: sqlite3.Connection, decision: Decision) -> str | None:
    """Kurzfassung des Kampagnen-Briefings für den Chefredakteur (None ohne Kampagne)."""
    if not decision.rules or not decision.rules.campaign_id:
        return None
    row = conn.execute("SELECT title, rules_json FROM campaigns WHERE id = ?", (decision.rules.campaign_id,)).fetchone()
    if row is None:
        return None
    rules = json.loads(row["rules_json"] or "{}")
    return f"{row['title']}: {rules.get('zusammenfassung', '')}".strip()


def chief_calls_today(conn: sqlite3.Connection, cfg: Config) -> int:
    lo = costs._day_bounds_utc(cfg, datetime.now(UTC))
    return conn.execute("SELECT COUNT(*) FROM costs WHERE purpose = 'chief' AND at >= ? AND at < ?", lo).fetchone()[0]


def min_score(cfg: Config, allowed: dict[tuple[str, str], Decision]) -> int:
    """Kampagnen-Footage hat eine eigene Schwelle (bezahlt pro View, Andy prüft im Review-Modus)."""
    any_dec = next(iter(allowed.values()))
    return cfg.editor.campaign_min_score if any_dec.rules and any_dec.rules.campaign_id else cfg.editor.min_score


def validate_decision(cfg: Config, d: ChiefDecision, window_s: float, allowed: dict[tuple[str, str], Decision],
                      original_lang: str) -> tuple[bool, str, dict]:
    """Prüft die Schwellen selbst – dem Modell wird nicht blind vertraut. Gibt (ok, Grund, Korrekturen) zurück."""
    g = cfg.gate
    score = d.rubrik.total()
    if d.entscheidung != "post":
        return False, f"Redaktion: {d.begruendung}", {}
    if score < (threshold := min_score(cfg, allowed)):
        return False, f"Score {score} < {threshold}", {}
    r = d.risiken
    if r.cutscene_risk >= g.cutscene_max or r.story_spoiler_risk >= g.spoiler_max:
        return False, "Cutscene/Spoiler-Risiko", {}
    others = {k: getattr(r, k) for k in RISKS if k not in ("cutscene_risk", "story_spoiler_risk")}
    if bad := [k for k, v in others.items() if v >= g.other_risk_max]:
        return False, "Risiko zu hoch: " + ", ".join(bad), {}
    start, end = max(0.0, d.start), min(window_s, d.ende)
    lo, hi = cfg.render.hard_len_s
    if not lo <= end - start <= hi:
        return False, f"Länge {end - start:.1f} s außerhalb {lo}–{hi} s", {}
    targets = sorted({t for (t, _l) in allowed} & set(d.zielplattformen))
    if not targets:
        return False, "keine erlaubte Zielplattform", {}
    langs = []
    for lang in d.sprachvarianten:
        dec = next((v for (t, l), v in allowed.items() if l == lang), None)
        if dec is None:
            continue
        if lang != original_lang and not dec.rules.translation_allowed:
            continue  # Übersetzung nur mit ausdrücklicher Erlaubnis
        langs.append(lang)
    if original_lang in {l for (_t, l) in allowed} and original_lang not in langs:
        langs.insert(0, original_lang)
    if not langs:
        return False, "keine erlaubte Sprache", {}
    return True, "ok", {"start": start, "ende": end, "score": score, "targets": targets, "languages": langs}


def process(conn: sqlite3.Connection, cfg: Config, cid: int, llm: LLM, http: httpx.Client) -> str:
    cand = conn.execute("SELECT * FROM candidates WHERE id = ?", (cid,)).fetchone()
    if cand is None or cand["status"] != "new":
        return "skip"
    stream = conn.execute("SELECT * FROM streams WHERE id = ?", (cand["stream_id"],)).fetchone()
    streamer = conn.execute("SELECT * FROM streamers WHERE id = ?", (stream["streamer_id"],)).fetchone()
    recorded_at = datetime.fromtimestamp(cand["t_start"], UTC)
    allowed = permitted(conn, cfg, stream, recorded_at)
    if not allowed:
        _set(conn, cid, "rejected_rights", "keine gültige Erlaubnis für diesen Moment")
        return "rejected_rights"
    if is_gta(stream) and recorded_at < cfg.release_at:
        _set(conn, cid, "rejected_gate", "Aufnahme vor dem Release")
        return "rejected_gate"

    video = cmedia.acquire(conn, cfg, cand, stream, http)
    window_s = cand["t_end"] - cand["t_start"]
    lang = streamer["language"] if streamer["language"] in LANGUAGES else "en"
    transcript = asr.transcribe(conn, cfg, cmedia.audio_wav(cfg, video), lang, window_s, http)
    conn.execute("UPDATE candidates SET transcript_json = ? WHERE id = ?",
                 (json.dumps(transcript, ensure_ascii=False) if transcript else None, cid))
    signals = json.loads(cand["signals_json"] or "{}")
    peak_offset = round(cand["peak_t"] - cand["t_start"], 1) if cand["peak_t"] else None

    any_dec = next(iter(allowed.values()))
    brief = campaign_brief(conn, any_dec)

    try:
        if transcript:
            pf = llm.structured(
                model=cfg.editor.prefilter_model, purpose="prefilter", system=_prompt("prefilter.md"),
                schema=PREFILTER_SCHEMA, out=Prefilter, effort="low", max_tokens=1500,
                content=[{"type": "text", "text": json.dumps({
                    "streamer": streamer["display_name"], "sprache_original": lang,
                    "kategorie": stream["game"] or ("Kampagnen-Footage" if brief else None),
                    "transkript": [[w["s"], w["w"]] for w in transcript["words"]],
                    "signale": signals, "spitze_bei_sekunde": peak_offset, "kampagne": brief}, ensure_ascii=False)}],
            )
            conn.execute("UPDATE candidates SET prefilter_json = ? WHERE id = ?",
                         (pf.model_dump_json() if pf else None, cid))
            if pf is None or not pf.keep:
                _set(conn, cid, "rejected_prefilter", pf.reason if pf else "Vorfilter ohne gültige Antwort")
                return "rejected_prefilter"
            if pf.rough_score < cfg.editor.prefilter_min_score:
                _set(conn, cid, "rejected_prefilter",
                     f"Vorfilter-Schätzung {pf.rough_score} unter {cfg.editor.prefilter_min_score}: {pf.reason}")
                return "rejected_prefilter"

        if chief_calls_today(conn, cfg) >= costs.chief_call_cap(cfg):
            _set(conn, cid, "skipped_budget", "Tagesobergrenze Chefredakteur erreicht")
            return "skipped_budget"
        payload = {
            "streamer": streamer["display_name"], "credit_handle": streamer["credit_handle"],
            "quelle": {"plattform": stream["platform"], "stream_id": stream["platform_stream_id"], "kandidat_id": cid},
            "sprache_original": lang, "fenster_dauer_s": window_s, "spitze_bei_sekunde": peak_offset,
            "transkript": transcript["words"] if transcript else "nicht verfügbar – Risiken nur aus Bildern, im Zweifel hoch",
            "signale": signals,
            "erlaubnis": {
                "zielplattformen": sorted({t for (t, _l) in allowed}),
                "sprachen": sorted({l for (_t, l) in allowed}),
                "uebersetzung_erlaubt": any_dec.rules.translation_allowed,
                "pflicht_hashtags": any_dec.rules.required_hashtags,
                "verbote": any_dec.rules.forbidden,
                "bezahlt": any_dec.rules.disclosure_required,
            },
            "zielkonten": [{"plattform": t, "sprache": l} for (t, l) in sorted(allowed)],
            "kampagne": brief,
            "schwelle": min_score(cfg, allowed),
        }
        images: list[dict] = []
        for label, b64 in cmedia.frames(cfg, video):
            images += [{"type": "text", "text": f"Standbild {label}"},
                       {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}}]
        if cfg.editor.visual_check:
            # 20.11.: über die Hälfte der Sonnet-Absagen waren Menüs, IRL, Facecam oder Cutscenes – das sieht Haiku billig
            vc = llm.structured(
                model=cfg.editor.prefilter_model, purpose="bildcheck", system=_prompt("bildcheck.md"),
                schema=VISUAL_SCHEMA, out=VisualCheck, effort="low", max_tokens=800,
                content=[{"type": "text", "text": json.dumps({
                    "streamer": streamer["display_name"], "kategorie": stream["game"], "kampagne": brief},
                    ensure_ascii=False)}, *images],
            )
            if vc is not None and not vc.gameplay_sichtbar:
                _set(conn, cid, "rejected_prefilter", f"Bildprüfung ({vc.problem}): {vc.reason}")
                return "rejected_prefilter"
        content: list[dict] = [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}, *images]
        decision = llm.structured(
            model=cfg.editor.chief_model, purpose="chief", system=_prompt("chefredakteur.md"),
            schema=CHIEF_SCHEMA, out=ChiefDecision, effort="medium", max_tokens=6000, content=content,
        )
    except BudgetExceeded as exc:
        _set(conn, cid, "skipped_budget", str(exc))
        return "skipped_budget"

    if decision is None:
        _set(conn, cid, "rejected_chief", "Chefredakteur ohne gültige Antwort")
        return "rejected_chief"
    ok, reason, fix = validate_decision(cfg, decision, window_s, allowed, lang)
    conn.execute("UPDATE candidates SET chief_json = ? WHERE id = ?",
                 (json.dumps({**decision.model_dump(), "_checked": fix}, ensure_ascii=False), cid))
    if not ok:
        _set(conn, cid, "rejected_chief", reason)
        return "rejected_chief"
    _set(conn, cid, "approved_for_render", f"Score {fix['score']}")
    jobs.enqueue(conn, RENDER_JOB, {"candidate_id": cid})
    return "approved_for_render"


def cleanup_work(cfg: Config, cid: int) -> None:
    for p in cmedia.work_dir(cfg).glob(f"cand-{cid}*"):
        p.unlink(missing_ok=True)

