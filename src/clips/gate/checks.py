"""Compliance-Gate (M8), fail-closed. Reihenfolge billig → teuer, jede Prüfung: pass | fail | review.

Ein `fail` stoppt. `review` geht an Telegram. Jede Entscheidung landet im audit_log (R8).
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from clips.core import tools
from clips.core.audit import audit
from clips.core.config import Config
from clips.editor.pipeline import permitted

# Hassrede/Beleidigungen (Wortstämme, DE/EN) → fail. Bewusst kurz; die Redaktion bewertet zusätzlich hassrede_risk.
HATE = re.compile(r"\b(n[i1!]gg\w*|f[a4]gg\w*|kanake\w*|neger\w*|schwuchtel\w*|zigeuner\w*|retard\w*|tranny\w*|"
                  r"kike\w*|spic\w*|chink\w*)\b", re.I)
# Starke Flüche → nur in den ersten Sekunden kritisch (Ausspielung, Werbeeignung) → review
STRONG = re.compile(r"\b(fuck\w*|motherf\w*|hurensohn\w*|fotze\w*|wichser\w*|ficken|fick\w*|cunt\w*)\b", re.I)


@dataclass
class Check:
    name: str
    result: str  # pass | fail | review
    reason: str = ""


def _letterboxed(cfg: Config, video: Path, start: float, dur: float) -> bool:
    """Schwarze Balken oben/unten (Filmsequenz) über weite Teile des Clips."""
    try:
        proc = tools.run([tools.ffmpeg(cfg), "-hide_banner", "-nostats", "-ss", f"{start:.2f}", "-t", f"{dur:.2f}",
                          "-i", str(video), "-vf", "fps=2,cropdetect=limit=24:round=2:reset=1", "-f", "null", "-"], 120)
    except tools.ToolError:
        return False
    info = tools.probe(cfg, video)
    h = next(s for s in info["streams"] if s["codec_type"] == "video")["height"]
    heights = [int(m) for m in re.findall(r"crop=\d+:(\d+):\d+:\d+", proc.stderr)]
    if not heights:
        return False
    boxed = sum(1 for x in heights if x < 0.88 * h)
    return boxed / len(heights) > 0.6


def run_checks(conn: sqlite3.Connection, cfg: Config, clip: sqlite3.Row) -> list[Check]:
    cand = conn.execute("SELECT * FROM candidates WHERE id = ?", (clip["candidate_id"],)).fetchone()
    stream = conn.execute("SELECT * FROM streams WHERE id = ?", (cand["stream_id"],)).fetchone()
    chief = json.loads(cand["chief_json"])
    fix = chief["_checked"]
    risks = chief["risiken"]
    recorded_at = datetime.fromtimestamp(cand["t_start"], UTC)
    out: list[Check] = []

    # 1. Rechte erneut (Zustand kann sich geändert haben)
    allowed = permitted(conn, cfg, stream, recorded_at)
    targets = sorted(t for (t, l) in allowed if l == clip["language"] and t in fix["targets"])
    out.append(Check("rights", "pass" if targets else "fail", ", ".join(targets) or "keine gültige Erlaubnis mehr"))
    if not targets:
        return out
    rules = next(v for (t, l), v in allowed.items() if l == clip["language"]).rules

    # 2. Aufnahme nach dem Release (kein Leak-Material)
    gta = (stream["game"] or "").lower().startswith("grand theft auto vi")
    out.append(Check("release", "pass" if not gta or recorded_at >= cfg.release_at else "fail",
                     recorded_at.isoformat() + ("" if gta else " (kein GTA-6-Material)")))

    # 3. Länge, Format, Pflichtfelder
    render = json.loads(clip["gate_json"] or "{}").get("render", {})
    lo, hi = cfg.render.hard_len_s
    fmt_ok = render.get("width") == 1080 and render.get("height") == 1920 and lo <= (clip["duration"] or 0) <= hi
    out.append(Check("format", "pass" if fmt_ok else "fail", f"{render.get('width')}x{render.get('height')}, {clip['duration']:.1f} s"))
    ass = Path(clip["file_path"]).with_suffix(".ass")
    ass_text = ass.read_text(encoding="utf-8") if ass.exists() else ""
    missing = []
    if rules.credit_required and "Credit" not in ass_text:
        missing.append("Quellenangabe")
    # Werbekennzeichnung: nicht mehr im Bild (Andy, 18.11.), sondern beim Posten in Caption/Plattform-Schalter
    # (publisher.plan/build_body; siehe test_publish)
    out.append(Check("required_fields", "fail" if missing else "pass", ", ".join(missing)))

    # 4. Duplikat: gleicher Moment derselben Quelle schon als Clip
    dup = conn.execute(
        "SELECT c2.id FROM clips c2 JOIN candidates k ON k.id = c2.candidate_id WHERE k.stream_id = ? AND c2.id != ? "
        "AND c2.language = ? AND COALESCE(c2.gate_passed, 1) = 1 AND k.t_start < ? AND k.t_end > ?",
        (cand["stream_id"], clip["id"], clip["language"], cand["t_end"] - 10, cand["t_start"] + 10),
    ).fetchone()
    out.append(Check("duplicate", "fail" if dup else "pass", f"überschneidet Clip #{dup[0]}" if dup else ""))

    # 5. Wortlisten
    transcript = json.loads(cand["transcript_json"]) if cand["transcript_json"] else None
    words = [w for w in (transcript or {}).get("words", []) if fix["start"] <= w["s"] <= fix["ende"]]
    text = " ".join(w["w"] for w in words)
    early = " ".join(w["w"] for w in words if w["s"] - fix["start"] < 3)
    if HATE.search(text):
        out.append(Check("hate_speech", "fail", "Wortliste Hassrede"))
    elif STRONG.search(early):
        out.append(Check("hate_speech", "review", "starker Fluch in den ersten Sekunden"))
    else:
        out.append(Check("hate_speech", "pass", "" if transcript else "kein Transkript"))

    # 6. Cutscene: Redaktionsflaggen + schwarze Balken
    video = Path(cfg.data_path / "work" / f"cand-{cand['id']}.mp4")
    boxed = video.exists() and _letterboxed(cfg, video, fix["start"], fix["ende"] - fix["start"])
    cut = max(risks["cutscene_risk"], risks["story_spoiler_risk"])
    out.append(Check("cutscene", "fail" if boxed or cut >= cfg.gate.cutscene_max else "pass",
                     "schwarze Balken" if boxed else f"Risiko {cut:.2f}"))

    # 7. Gewalt in den ersten 15 s / Startbild
    v = risks["gewalt_erste_15s"]
    out.append(Check("violence_first_15s", "fail" if v > 0.3 else "pass", f"Risiko {v:.2f}"))

    # 8. Musik (GTA-Radio, Club)
    m = risks["musik_risk"]
    out.append(Check("music", "fail" if m >= cfg.gate.other_risk_max else ("review" if m >= 0.3 else "pass"), f"Risiko {m:.2f}"))

    # 9. Sexuelle Inhalte, Minderjährige, erkennbare Dritte
    worst = max(risks["sexual_risk"], risks["dritte_personen_risk"])
    out.append(Check("sensitive", "fail" if worst >= cfg.gate.other_risk_max else "pass", f"Risiko {worst:.2f}"))

    # 10. Kampagnenregeln
    camp = conn.execute("SELECT * FROM campaigns WHERE id = ?", (rules.campaign_id,)).fetchone() if rules.campaign_id else None
    # KI-Verbot der Kampagne meint komplett erzeugte Videos; unsere Clips sind echtes Stream-Material mit KI-Schnitt
    # (Andy, 19.11.2026) – daher kein Ausschluss mehr, nur Vermerk.
    ai_note = "KI-Verbot: echtes Material, nur KI-Schnitt" if camp and camp["ai_content_forbidden"] else ""
    if "negative_portrayal" in rules.forbidden and risks["negativdarstellung_risk"] >= 0.3:
        out.append(Check("campaign_rules", "fail", "Negativdarstellung verboten"))
    elif "logos" in rules.forbidden:
        out.append(Check("campaign_rules", "review", "Kampagne verbietet Logos – bitte Bild prüfen"))
    else:
        out.append(Check("campaign_rules", "pass", ai_note))
    return out


def evaluate(conn: sqlite3.Connection, cfg: Config, clip_id: int) -> str:
    """Führt alle Prüfungen aus, speichert sie und gibt 'pass' | 'fail' | 'review' zurück. Fehler → fail."""
    clip = conn.execute("SELECT * FROM clips WHERE id = ?", (clip_id,)).fetchone()
    try:
        checks = run_checks(conn, cfg, clip)
    except Exception as exc:
        checks = [Check("error", "fail", f"{type(exc).__name__}: {exc}")]
    result = "fail" if any(c.result == "fail" for c in checks) else ("review" if any(c.result == "review" for c in checks) else "pass")
    gate = json.loads(clip["gate_json"] or "{}")
    gate["checks"] = [asdict(c) for c in checks]
    gate["result"] = result
    conn.execute("UPDATE clips SET gate_json = ?, gate_passed = ? WHERE id = ?",
                 (json.dumps(gate, ensure_ascii=False), {"pass": 1, "fail": 0}.get(result), clip_id))
    for c in checks:
        audit(conn, "gate", f"gate.{c.name}", f"clip:{clip_id}", c.result, c.reason)
    return result
