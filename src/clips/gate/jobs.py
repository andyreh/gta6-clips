"""Gate-Job: Prüfen → im Freigabe-Modus Video an Telegram, in Automatik direkt zum Posten.

Kampagnen-Clips gehen auch im Freigabe-Modus automatisch raus, sobald Andy die letzten
`gate.campaign_auto_after` Kampagnen-Clips ohne Ablehnung freigegeben hat (Andy, 18.11.). Er bekommt jeden
dieser Clips trotzdem zu sehen, mit einem Knopf „Nicht posten“; der zählt als Ablehnung und stoppt die Automatik.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from collections.abc import Awaitable, Callable
from pathlib import Path

from clips.core import flags, jobs
from clips.core.audit import audit
from clips.core.config import Config
from clips.core.kinds import GATE_JOB, MODE_AUTO_FLAG, PUBLISH_JOB
from clips.gate.checks import evaluate

SendVideo = Callable[[Path, str, list[tuple[str, str]]], Awaitable[None]]


def effective_mode(conn: sqlite3.Connection, cfg: Config) -> str:
    return "auto" if flags.is_set(conn, MODE_AUTO_FLAG) else cfg.mode


def campaign_auto(conn: sqlite3.Connection, cfg: Config, clip_id: int) -> bool:
    """Kampagnen-Clip und die letzten N Entscheidungen über Kampagnen-Clips waren alle Freigaben."""
    n = cfg.gate.campaign_auto_after
    kind = conn.execute("SELECT p.kind FROM clips c JOIN permissions p ON p.id = c.permission_id WHERE c.id = ?",
                        (clip_id,)).fetchone()
    if n <= 0 or kind is None or kind["kind"] != "campaign":
        return False
    rows = conn.execute(
        "SELECT a.action FROM audit_log a JOIN clips c ON a.subject = 'clip:' || c.id "
        "JOIN permissions p ON p.id = c.permission_id "
        "WHERE a.action IN ('review.approve', 'review.reject') AND p.kind = 'campaign' ORDER BY a.id DESC LIMIT ?",
        (n,)).fetchall()
    return len(rows) >= n and all(r["action"] == "review.approve" for r in rows)


def review_caption(conn: sqlite3.Connection, clip_id: int) -> str:
    clip = conn.execute("SELECT * FROM clips WHERE id = ?", (clip_id,)).fetchone()
    cand = conn.execute("SELECT * FROM candidates WHERE id = ?", (clip["candidate_id"],)).fetchone()
    stream = conn.execute("SELECT * FROM streams WHERE id = ?", (cand["stream_id"],)).fetchone()
    streamer = conn.execute("SELECT * FROM streamers WHERE id = ?", (stream["streamer_id"],)).fetchone()
    chief = json.loads(cand["chief_json"])
    gate = json.loads(clip["gate_json"])
    reviews = [f"⚠️ {c['name']}: {c['reason']}" for c in gate.get("checks", []) if c["result"] == "review"]
    paid = conn.execute("SELECT disclosure_required, kind FROM permissions WHERE id = ?", (clip["permission_id"],)).fetchone()
    lines = [
        f"Clip #{clip_id} · {streamer['display_name']} ({stream['platform']}) · {clip['language'].upper()} · "
        f"{clip['duration']:.0f} s · Score {chief['_checked']['score']}",
        f"Hook: {chief['hook_text']}",
        f"Titel: {chief['titel_de'] if clip['language'] == 'de' else chief['titel_en']}",
        f"Ziele: {', '.join(chief['_checked']['targets'])} · {'bezahlt (Werbung)' if paid and paid['disclosure_required'] else 'unbezahlt'}",
        f"Warum: {chief['begruendung'][:200]}",
        *reviews,
    ]
    return "\n".join(lines)[:1000]


def fail_text(conn: sqlite3.Connection, clip_id: int) -> str:
    """Kurzmeldung, warum ein fertiger Clip am Gate hängen blieb."""
    row = conn.execute("SELECT c.gate_json, s.display_name FROM clips c JOIN candidates k ON k.id = c.candidate_id "
                       "JOIN streams st ON st.id = k.stream_id JOIN streamers s ON s.id = st.streamer_id "
                       "WHERE c.id = ?", (clip_id,)).fetchone()
    gate = json.loads(row["gate_json"] or "{}") if row else {}
    why = "; ".join(f"{c['name']}: {c['reason']}" for c in gate.get("checks", []) if c["result"] == "fail")
    return f"🚧 Clip {clip_id} ({row['display_name'] if row else '?'}) am Gate gestoppt – {why or 'unbekannt'}"


def make_handlers(conn: sqlite3.Connection, cfg: Config, send_video: SendVideo, notify) -> dict[str, jobs.Handler]:
    async def gate(payload: dict) -> None:
        clip_id = int(payload["clip_id"])
        result = await asyncio.to_thread(evaluate, conn, cfg, clip_id)
        if result == "fail":
            await notify(fail_text(conn, clip_id), [])  # Andy will Hindernisse laufend sehen (19.11.)
            return
        if result == "pass" and effective_mode(conn, cfg) == "auto":
            conn.execute("UPDATE clips SET approved_by = 'auto' WHERE id = ?", (clip_id,))
            jobs.enqueue(conn, PUBLISH_JOB, {"clip_id": clip_id})
            return
        path = Path(conn.execute("SELECT file_path FROM clips WHERE id = ?", (clip_id,)).fetchone()[0])
        if result == "pass" and campaign_auto(conn, cfg, clip_id):
            conn.execute("UPDATE clips SET approved_by = 'auto-kampagne' WHERE id = ?", (clip_id,))
            audit(conn, "gate", "review.auto", f"clip:{clip_id}", "approve", "Kampagnen-Automatik")
            jobs.enqueue(conn, PUBLISH_JOB, {"clip_id": clip_id})
            await send_video(path, "Automatisch freigegeben (Kampagne). Wird nach Plan gepostet.\n"
                             + review_caption(conn, clip_id), [("Nicht posten", f"cancel:clip:{clip_id}")])
            return
        await send_video(path, review_caption(conn, clip_id),
                         [("Freigeben", f"approve:clip:{clip_id}"), ("Ablehnen", f"reject:clip:{clip_id}")])

    return {GATE_JOB: gate}


def review_stats(conn: sqlite3.Connection) -> tuple[int, int]:
    """(Anzahl Freigabe-Entscheidungen, davon abgelehnt) – für D5 (< 5 % Ablehnung über 50 Clips)."""
    rows = conn.execute("SELECT decision FROM audit_log WHERE action IN ('review.approve','review.reject')").fetchall()
    return len(rows), sum(1 for r in rows if r["decision"] == "reject")
