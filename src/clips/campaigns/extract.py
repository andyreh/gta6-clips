"""Kampagnenregeln automatisch auslesen (Sonnet) und daraus Erlaubnis-Entwürfe anlegen.

Ablauf: Detailseite lesen → Claude überträgt das Briefing ins feste Format → Streamer im Register zuordnen
→ Erlaubnis als Entwurf (Nachweis: gespeicherter Seitenstand) → Andy aktiviert per Knopf.
Nur was nicht bestimmbar ist, landet als Frage bei Andy.
"""

from __future__ import annotations

import base64
import json
import re
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from clips.campaigns import details as details_mod
from clips.core.audit import audit
from clips.core.config import ROOT, Config
from clips.core.db import iso, utcnow
from clips.editor.llm import LLM
from clips.rights import registry


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StreamerRef(_M):
    name: str
    plattform: Literal["twitch", "kick", "youtube", "unbekannt"]
    login: str | None = None


class CampaignRules(_M):
    streamer: list[StreamerRef]
    quelle: Literal["kampagnen_footage", "livestreams"]
    sprachen: list[Literal["de", "en"]] = Field(default_factory=lambda: ["en"])
    pflicht_hashtags: list[str] = Field(default_factory=list)
    credit_text: str | None = None
    pflicht_beschreibung: str | None = None
    footage_von: str | None = None
    footage_bis: str | None = None
    kampagnenende: str | None = None
    verbote: list[str] = Field(default_factory=list)
    ki_verboten: bool = False
    publikum_vorgabe: str | None = None
    mindest_views: int | None = None
    einreichungsfrist_minuten: int | None = None
    externe_regeln_url: str | None = None
    offene_fragen: list[str] = Field(default_factory=list)
    zusammenfassung: str = Field(max_length=600)


_S = {"type": "string"}
_NS = {"anyOf": [{"type": "string"}, {"type": "null"}]}
RULES_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["streamer", "quelle", "sprachen", "pflicht_hashtags", "credit_text", "pflicht_beschreibung", "footage_von",
                 "footage_bis", "kampagnenende", "verbote", "ki_verboten", "publikum_vorgabe", "mindest_views",
                 "einreichungsfrist_minuten", "externe_regeln_url", "offene_fragen", "zusammenfassung"],
    "properties": {
        "streamer": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                     "required": ["name", "plattform", "login"],
                     "properties": {"name": _S, "plattform": {"type": "string", "enum": ["twitch", "kick", "youtube", "unbekannt"]},
                                    "login": _NS}}},
        "quelle": {"type": "string", "enum": ["kampagnen_footage", "livestreams"]},
        "sprachen": {"type": "array", "items": {"type": "string", "enum": ["de", "en"]}},
        "pflicht_hashtags": {"type": "array", "items": _S},
        "credit_text": _NS, "pflicht_beschreibung": _NS, "footage_von": _NS, "footage_bis": _NS, "kampagnenende": _NS,
        "verbote": {"type": "array", "items": _S},
        "ki_verboten": {"type": "boolean"},
        "publikum_vorgabe": _NS,
        "mindest_views": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
        "einreichungsfrist_minuten": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
        "externe_regeln_url": _NS,
        "offene_fragen": {"type": "array", "items": _S},
        "zusammenfassung": _S,
    },
}

AWAIT_KEY = "await_campaign_rules"


# ---------------------------------------------------------------- Zustand „wartet auf Zusatzregeln“


def set_awaiting(conn: sqlite3.Connection, campaign_id: int | None) -> None:
    conn.execute("INSERT INTO flags (name, value, set_at, set_by) VALUES (?, ?, ?, 'campaigns') "
                 "ON CONFLICT(name) DO UPDATE SET value = excluded.value, set_at = excluded.set_at",
                 (AWAIT_KEY, str(campaign_id or 0), iso(utcnow())))


def awaiting(conn: sqlite3.Connection) -> int | None:
    row = conn.execute("SELECT value, set_at FROM flags WHERE name = ?", (AWAIT_KEY,)).fetchone()
    if not row or row["value"] in ("0", ""):
        return None
    if utcnow() - datetime.fromisoformat(row["set_at"].replace("Z", "+00:00")) > timedelta(hours=12):
        return None
    return int(row["value"])


def add_extra(conn: sqlite3.Connection, campaign_id: int, text: str | None = None, image: str | None = None) -> None:
    row = conn.execute("SELECT extra_rules FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    extras = json.loads(row["extra_rules"] or "[]") if row else []
    extras.append({"text": text, "image": image, "at": iso(utcnow())})
    conn.execute("UPDATE campaigns SET extra_rules = ? WHERE id = ?", (json.dumps(extras, ensure_ascii=False), campaign_id))


# ---------------------------------------------------------------- Auslesen


def read_rules(conn: sqlite3.Connection, cfg: Config, llm: LLM, campaign_id: int, http=None) -> tuple[CampaignRules | None, dict]:
    camp = conn.execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    det = details_mod.fetch(camp["url"], http) if camp["url"] else {"url": None, "structured": None, "text": ""}
    conn.execute("UPDATE campaigns SET details_json = ? WHERE id = ?", (json.dumps(det, ensure_ascii=False), campaign_id))
    extras = json.loads(camp["extra_rules"] or "[]")
    register = [{"name": r["display_name"], "plattform": r["platform"], "login": r["login"]}
                for r in conn.execute("SELECT display_name, platform, login FROM streamers WHERE status != 'blocked'")]
    payload = {
        "heute": utcnow().date().isoformat(),
        "kampagnenseite": {k: v for k, v in (det["structured"] or {"name": camp["title"]}).items() if k != "hidden_until_join"},
        "versteckt_nach_beitritt": (det["structured"] or {}).get("hidden_until_join", {}),
        "beschreibung": (det["structured"] or {}).get("description") or det["text"][:8000],
        "zusaetzliche_regeln_von_andy": [e["text"] for e in extras if e.get("text")],
        "streamer_im_register": register,
    }
    content: list[dict] = [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]
    for e in extras:
        if e.get("image") and Path(e["image"]).exists():
            data = base64.standard_b64encode(Path(e["image"]).read_bytes()).decode()
            content += [{"type": "text", "text": "Screenshot von Andy:"},
                        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}}]
    rules = llm.structured(model=cfg.editor.chief_model, purpose="campaign_rules",
                           system=(ROOT / "prompts" / "campaign_rules.md").read_text(encoding="utf-8"),
                           schema=RULES_SCHEMA, out=CampaignRules, effort="low", max_tokens=3000, content=content)
    return rules, det


def _when(value: str | None, end: bool = False) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
        # Nur Datum: großzügig über Zeitzonen (US-Streams laufen über Mitternacht UTC)
        dt = dt + timedelta(days=1, hours=12) if end else dt - timedelta(hours=12)
    return dt


def _resolve(conn: sqlite3.Connection, ref: StreamerRef) -> tuple[int | None, str | None]:
    key = re.sub(r"[^a-z0-9]", "", ref.name.lower())
    for r in conn.execute("SELECT * FROM streamers"):
        if ref.login and r["login"] == ref.login.lower() and (ref.plattform in (r["platform"], "unbekannt")):
            return r["id"], None
        if key and key in (re.sub(r"[^a-z0-9]", "", (r["display_name"] or "").lower()), r["login"]) and \
                ref.plattform in (r["platform"], "unbekannt"):
            return r["id"], None
    if ref.plattform != "unbekannt" and ref.login:
        sid = registry.add_streamer(conn, ref.plattform, ref.login, ref.name, status="watch", actor="campaigns")
        return sid, None
    return None, f"Auf welcher Plattform und unter welchem Kanalnamen streamt {ref.name}? (z. B. twitch:name)"


def apply(conn: sqlite3.Connection, cfg: Config, campaign_id: int, rules: CampaignRules, det: dict) -> tuple[list[int], list[str]]:
    """Legt Erlaubnis-Entwürfe an (alte Entwürfe der Kampagne werden ersetzt). Gibt (Entwurf-IDs, offene Fragen) zurück."""
    camp = conn.execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    st = det.get("structured") or {}
    targets = [p for p in st.get("platforms", []) if p in ("tiktok", "youtube", "instagram")] or ["tiktok", "youtube", "instagram"]
    payout = next(iter(st.get("payouts", {}).values()), {})
    conn.execute(
        "UPDATE campaigns SET status = CASE WHEN status IN ('seen','rejected') THEN 'joined' ELSE status END, "
        "rate_per_1k_usd = COALESCE(?, rate_per_1k_usd), min_payout_usd = ?, max_payout_usd = ?, budget_left_usd = COALESCE(?, budget_left_usd), "
        "submit_deadline_minutes = ?, min_views_threshold = ?, audience_geo_rule = ?, language_rule = ?, "
        "ai_content_forbidden = ?, ends_at = ?, rules_json = ? WHERE id = ?",
        (payout.get("rate_per_1k_usd"), payout.get("min_payout_usd"), payout.get("max_payout_usd"), st.get("budget_left_usd"),
         rules.einreichungsfrist_minuten or 30, rules.mindest_views, rules.publikum_vorgabe, ",".join(rules.sprachen),
         int(rules.ki_verboten), iso(e) if (e := _when(rules.kampagnenende, end=True)) else None,
         rules.model_dump_json(), campaign_id),
    )
    for old in conn.execute("SELECT id FROM permissions WHERE campaign_id = ? AND confirmed_by_owner_at IS NULL "
                            "AND revoked_at IS NULL", (campaign_id,)).fetchall():
        registry.revoke(conn, old["id"], "durch neu ausgelesene Regeln ersetzt", actor="campaigns")

    evidence_dir = cfg.data_path / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    snap = evidence_dir / f"campaign-{campaign_id}-{utcnow():%Y%m%dT%H%M%S}.json"
    snap.write_text(json.dumps({"details": det, "rules": rules.model_dump(), "extras": json.loads(camp["extra_rules"] or "[]")},
                               ensure_ascii=False, indent=1), encoding="utf-8")

    questions = list(rules.offene_fragen)
    created = []
    for ref in rules.streamer or []:
        sid, q = _resolve(conn, ref)
        if q:
            questions.append(q)
            continue
        platform = conn.execute("SELECT platform FROM streamers WHERE id = ?", (sid,)).fetchone()["platform"]
        if rules.quelle == "kampagnen_footage" or platform == "youtube":
            modes = ["local_file"]
        else:
            modes = ["recorder", "official"]
        forbidden = [v for v in rules.verbote] + (["ai_content"] if rules.ki_verboten else [])
        pid = registry.add_permission(
            conn, sid, "campaign", targets, list(rules.sprachen) or ["en"], modes,
            evidence_path=str(snap), evidence_url=camp["url"], campaign_id=campaign_id,
            valid_until=_when(rules.kampagnenende, end=True),
            footage_from=_when(rules.footage_von), footage_until=_when(rules.footage_bis, end=True),
            credit_text=rules.credit_text, required_hashtags=rules.pflicht_hashtags,
            required_description=rules.pflicht_beschreibung, forbidden=forbidden,
            notes=f"automatisch aus Kampagne #{campaign_id} ausgelesen", actor="campaigns",
        )
        created.append(pid)
    if not rules.streamer:
        questions.append("Welcher Streamer gehört zu dieser Kampagne? (z. B. twitch:name)")
    hidden = st.get("hidden_until_join") or {}
    extras = json.loads(camp["extra_rules"] or "[]")
    if (hidden.get("contentRules") or hidden.get("creatorRequirements")) and not extras:
        questions.append(f"Nach dem Beitritt zeigt die Seite {hidden.get('contentRules', 0) + hidden.get('creatorRequirements', 0)} "
                         "weitere Regeln – bitte als Text oder Screenshot schicken.")
    audit(conn, "campaigns", "campaign.rules_extracted", f"campaign:{campaign_id}", "draft",
          details={"permissions": created, "questions": questions})
    return created, questions


def summary(conn: sqlite3.Connection, campaign_id: int, rules: CampaignRules, det: dict, drafts: list[int], questions: list[str]) -> str:
    camp = conn.execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    st = det.get("structured") or {}
    lines = [f"Kampagne #{campaign_id} ausgelesen: {st.get('name') or camp['title']}", rules.zusammenfassung]
    if drafts:
        names = [conn.execute("SELECT s.display_name, s.platform, p.ingest_modes FROM permissions p JOIN streamers s "
                              "ON s.id = p.streamer_id WHERE p.id = ?", (d,)).fetchone() for d in drafts]
        lines.append("Streamer: " + ", ".join(f"{n['display_name']} ({n['platform']}, {', '.join(json.loads(n['ingest_modes']))})" for n in names))
    pay = next(iter(st.get("payouts", {}).values()), None)
    if pay:
        lines.append(f"{', '.join(st.get('platforms', []))} · {pay['rate_per_1k_usd']:.2f} $/1.000 · min {pay['min_payout_usd']:.0f} $ · "
                     f"max {pay['max_payout_usd']:.0f} $ je Clip")
    rules_line = []
    if rules.pflicht_hashtags:
        rules_line.append("Hashtags " + " ".join(rules.pflicht_hashtags))
    if rules.credit_text:
        rules_line.append(f"Credit {rules.credit_text}")
    if rules.verbote or rules.ki_verboten:
        rules_line.append("Verbote " + ", ".join(rules.verbote + (["KI-Inhalte"] if rules.ki_verboten else [])))
    if rules.footage_von or rules.footage_bis:
        rules_line.append(f"Footage {rules.footage_von or '…'} bis {rules.footage_bis or '…'}")
    if rules.publikum_vorgabe:
        rules_line.append(f"Publikum {rules.publikum_vorgabe}")
    rules_line.append(f"Frist {rules.einreichungsfrist_minuten or 30} min")
    lines.append(" · ".join(rules_line))
    if rules.quelle == "kampagnen_footage":
        lines.append(f"Material: nur das bereitgestellte Footage → nach dem Beitritt herunterladen und in den Ordner "
                     f"data/inbox/kampagne-{campaign_id} legen.")
    if rules.externe_regeln_url:
        lines.append(f"Weitere Regeln extern: {rules.externe_regeln_url}")
    if questions:
        lines.append("Offen:\n" + "\n".join(f"• {q}" for q in questions))
        lines.append("Antworte einfach hier im Chat (Text oder Screenshot), ich lese dann neu ein.")
    return "\n".join(lines)[:3900]
