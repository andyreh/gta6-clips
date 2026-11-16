"""Gate-Job: Prüfen → im Freigabe-Modus Video an Telegram, in Automatik direkt zum Posten."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from collections.abc import Awaitable, Callable
from pathlib import Path

from clips.core import flags, jobs
from clips.core.config import Config
from clips.core.kinds import GATE_JOB, MODE_AUTO_FLAG, PUBLISH_JOB
from clips.gate.checks import evaluate

SendVideo = Callable[[Path, str, list[tuple[str, str]]], Awaitable[None]]


def effective_mode(conn: sqlite3.Connection, cfg: Config) -> str:
    return "auto" if flags.is_set(conn, MODE_AUTO_FLAG) else cfg.mode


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


def make_handlers(conn: sqlite3.Connection, cfg: Config, send_video: SendVideo, notify) -> dict[str, jobs.Handler]:
    async def gate(payload: dict) -> None:
        clip_id = int(payload["clip_id"])
        result = await asyncio.to_thread(evaluate, conn, cfg, clip_id)
        if result == "fail":
            return
        if result == "pass" and effective_mode(conn, cfg) == "auto":
            conn.execute("UPDATE clips SET approved_by = 'auto' WHERE id = ?", (clip_id,))
            jobs.enqueue(conn, PUBLISH_JOB, {"clip_id": clip_id})
            return
        path = Path(conn.execute("SELECT file_path FROM clips WHERE id = ?", (clip_id,)).fetchone()[0])
        await send_video(path, review_caption(conn, clip_id),
                         [("Freigeben", f"approve:clip:{clip_id}"), ("Ablehnen", f"reject:clip:{clip_id}")])

    return {GATE_JOB: gate}


def review_stats(conn: sqlite3.Connection) -> tuple[int, int]:
    """(Anzahl Freigabe-Entscheidungen, davon abgelehnt) – für D5 (< 5 % Ablehnung über 50 Clips)."""
    rows = conn.execute("SELECT decision FROM audit_log WHERE action IN ('review.approve','review.reject')").fetchall()
    return len(rows), sum(1 for r in rows if r["decision"] == "reject")
