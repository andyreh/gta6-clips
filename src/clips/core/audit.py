"""Audit-Log (R8): jede Gate-Entscheidung und jeder Post mit Begründung."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from clips.core.db import iso, utcnow


def audit(
    conn: sqlite3.Connection,
    actor: str,
    action: str,
    subject: str = "",
    decision: str = "",
    reason: str = "",
    details: dict[str, Any] | None = None,
) -> int:
    cur = conn.execute(
        "INSERT INTO audit_log (at, actor, action, subject, decision, reason, details_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            iso(utcnow()),
            actor,
            action,
            subject,
            decision,
            reason,
            json.dumps(details, ensure_ascii=False, default=str) if details else None,
        ),
    )
    return cur.lastrowid


def recent(conn: sqlite3.Connection, limit: int = 20) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
