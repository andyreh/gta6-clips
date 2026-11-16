"""Wiederkehrende Signal-Jobs: Chat abgleichen und schreiben, Audio auswerten, Zuschauer-Clips holen,
Spitzen erkennen und Kandidaten an die Redaktion übergeben."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from clips.core import jobs
from clips.core.config import Config
from clips.core.db import utcnow
from clips.discovery.run import watchlist
from clips.discovery.twitch import TwitchClient
from clips.signals import audio, fuse, viewer_clips
from clips.signals.chat import ChatCounter, TwitchChat

log = logging.getLogger(__name__)

CHAT_JOB, AUDIO_JOB, CLIPS_JOB, DETECT_JOB = "signals.chat", "signals.audio", "signals.viewer_clips", "signals.detect"
EDITOR_JOB = "editor.candidate"


def media_ready(row: sqlite3.Row) -> bool:
    """Lässt sich aus diesem Stream ein Clip holen? (Puffer vorhanden oder offizieller Weg)"""
    if row["ingest_mode"] == "official":
        return row["platform"] == "twitch"
    return bool(row["buffer_dir"]) and Path(row["buffer_dir"]).exists()


def make_handlers(conn: sqlite3.Connection, cfg: Config, chat: TwitchChat, counter: ChatCounter,
                  twitch: TwitchClient | None) -> dict[str, jobs.Handler]:
    vod_cache: dict[str, datetime] = {}

    async def chat_sync(payload: dict) -> None:
        jobs.ensure_scheduled(conn, CHAT_JOB, utcnow() + timedelta(seconds=15))
        counter.flush(conn)
        wanted = {r["login"]: r["id"] for r in watchlist(conn, 50) if r["platform"] == "twitch"}
        await chat.set_channels(wanted)
        if wanted:
            chat.start()

    async def audio_scan(payload: dict) -> None:
        jobs.ensure_scheduled(conn, AUDIO_JOB, utcnow() + timedelta(seconds=30))
        for r in watchlist(conn, 50):
            if r["ingest_mode"] in ("recorder", "local_file") and r["buffer_dir"] and Path(r["buffer_dir"]).exists():
                await asyncio.to_thread(audio.process_new_segments, conn, cfg, r["id"], Path(r["buffer_dir"]))

    async def clips_poll(payload: dict) -> None:
        jobs.ensure_scheduled(conn, CLIPS_JOB, utcnow() + timedelta(seconds=60))
        if twitch is None:
            return
        for r in watchlist(conn, 50):
            uid = conn.execute("SELECT platform_user_id FROM streamers WHERE id = ?", (r["streamer_id"],)).fetchone()[0]
            if r["platform"] == "twitch" and uid:
                try:
                    await asyncio.to_thread(viewer_clips.poll, conn, twitch, r, uid, vod_cache=vod_cache)
                except Exception as exc:
                    log.warning("viewer_clips_failed", extra={"stream": r["id"], "error": str(exc)})

    async def detect(payload: dict) -> None:
        jobs.ensure_scheduled(conn, DETECT_JOB, utcnow() + timedelta(seconds=60))
        counter.flush(conn)
        for r in watchlist(conn, 50):
            if not media_ready(r):
                continue
            for cid in fuse.create_candidates(conn, cfg, r):
                jobs.enqueue(conn, EDITOR_JOB, {"candidate_id": cid})

    return {CHAT_JOB: chat_sync, AUDIO_JOB: audio_scan, CLIPS_JOB: clips_poll, DETECT_JOB: detect}


def schedule(conn: sqlite3.Connection) -> None:
    for kind in (CHAT_JOB, AUDIO_JOB, CLIPS_JOB, DETECT_JOB):
        jobs.ensure_scheduled(conn, kind)
