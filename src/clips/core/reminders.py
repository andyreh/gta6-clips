"""Erinnerungen an Andy per Telegram zu einem festen Zeitpunkt (Job mit Text im Payload)."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from clips.core import jobs

JOB = "reminder.telegram"


def add(conn: sqlite3.Connection, when: datetime, text: str) -> int:
    return jobs.enqueue(conn, JOB, {"text": text}, run_at=when)


def make_handlers(notify) -> dict[str, jobs.Handler]:
    async def handler(payload: dict) -> None:
        await notify(f"Erinnerung: {payload['text']}", [])

    return {JOB: handler}
