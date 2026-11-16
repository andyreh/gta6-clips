"""Wiederkehrende Ingest-Jobs: Mitschnitte abgleichen (30 s) und Platte prüfen (5 min)."""

from __future__ import annotations

import sqlite3
from datetime import timedelta

from clips.core import jobs
from clips.core.config import Config
from clips.core.db import utcnow
from clips.ingest import storage
from clips.ingest.recorder import Notify, Recorder

SYNC_JOB = "ingest.sync"
STORAGE_JOB = "storage.check"


def make_handlers(conn: sqlite3.Connection, cfg: Config, notify: Notify, recorder: Recorder) -> dict[str, jobs.Handler]:
    state = {"last": "ok"}

    async def sync(payload: dict) -> None:
        jobs.ensure_scheduled(conn, SYNC_JOB, utcnow() + timedelta(seconds=30))
        await recorder.sync(conn)

    async def check(payload: dict) -> None:
        jobs.ensure_scheduled(conn, STORAGE_JOB, utcnow() + timedelta(minutes=5))
        result = storage.enforce(conn, cfg)
        if result != state["last"] and result == "paused":
            await notify(f"Platte fast voll (unter {cfg.storage.min_free_pct_pause:.0f} % frei): Mitschnitt pausiert. "
                         "Bitte Speicher frei machen.", [])
        elif state["last"] == "paused" and result != "paused":
            await notify("Wieder genug Speicher: Mitschnitt läuft weiter.", [])
        state["last"] = result

    return {SYNC_JOB: sync, STORAGE_JOB: check}


def schedule(conn: sqlite3.Connection) -> None:
    jobs.ensure_scheduled(conn, SYNC_JOB)
    jobs.ensure_scheduled(conn, STORAGE_JOB)
