"""Persistente Schalter: Pause und Notbremse (R7). Liegen in der DB, überleben Neustarts.

- pause: hält neue Posts an, /resume hebt sie auf.
- stop:  Notbremse, hält sofort alle Posts an; Aufheben nur mit ausdrücklicher Bestätigung.
"""

from __future__ import annotations

import sqlite3

from clips.core.audit import audit
from clips.core.db import iso, utcnow

PAUSE = "pause"
STOP = "stop"


def is_set(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute("SELECT value FROM flags WHERE name = ?", (name,)).fetchone()
    return row is not None and row["value"] == "1"


def set_flag(conn: sqlite3.Connection, name: str, on: bool, by: str) -> None:
    conn.execute(
        "INSERT INTO flags (name, value, set_at, set_by) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(name) DO UPDATE SET value = excluded.value, set_at = excluded.set_at, "
        "set_by = excluded.set_by",
        (name, "1" if on else "0", iso(utcnow()), by),
    )
    audit(conn, by, f"flag.{name}", name, "on" if on else "off")


def emergency_stop(conn: sqlite3.Connection, by: str) -> None:
    set_flag(conn, STOP, True, by)


def pause(conn: sqlite3.Connection, by: str) -> None:
    set_flag(conn, PAUSE, True, by)


def resume(conn: sqlite3.Connection, by: str, release_stop: bool = False) -> bool:
    """Hebt die Pause auf. Die Notbremse nur mit release_stop=True. Gibt zurück, ob Posten wieder erlaubt ist."""
    set_flag(conn, PAUSE, False, by)
    if release_stop:
        set_flag(conn, STOP, False, by)
    return posting_allowed(conn)


def posting_allowed(conn: sqlite3.Connection) -> bool:
    """Fail-closed: Fehler beim Lesen gelten als 'nicht erlaubt'."""
    try:
        return not (is_set(conn, STOP) or is_set(conn, PAUSE))
    except Exception:
        return False
