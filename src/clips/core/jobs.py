"""Persistente Job-Tabelle mit Wiederholungen (exponentiell, max. 5 Versuche)."""

from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

from clips.core.db import iso, utcnow

log = logging.getLogger(__name__)

Handler = Callable[[dict[str, Any]], Awaitable[None] | None]

PENDING, RUNNING, DONE, DEAD = "pending", "running", "done", "dead"

# Aufräumen, wenn ein Job endgültig scheitert (z. B. Kandidat abschließen statt ewig „new“): Art → fn(conn, payload, Fehler)
ON_DEAD: dict[str, Callable[[sqlite3.Connection, dict[str, Any], str], None]] = {}


def enqueue(
    conn: sqlite3.Connection, kind: str, payload: dict[str, Any] | None = None, run_at: datetime | None = None
) -> int:
    cur = conn.execute(
        "INSERT INTO jobs (kind, payload, run_at, attempts, status) VALUES (?, ?, ?, 0, ?)",
        (kind, json.dumps(payload or {}, ensure_ascii=False), iso(run_at or utcnow()), PENDING),
    )
    return cur.lastrowid


def ensure_scheduled(conn: sqlite3.Connection, kind: str, run_at: datetime | None = None) -> int | None:
    """Für wiederkehrende Jobs: legt einen an, wenn noch keiner dieser Art wartet."""
    if conn.execute("SELECT 1 FROM jobs WHERE kind = ? AND status = ?", (kind, PENDING)).fetchone():
        return None
    return enqueue(conn, kind, {}, run_at)


def _lane_sql(kinds: frozenset[str] | None, exclude: frozenset[str] | None) -> tuple[str, list[str]]:
    if kinds:
        return f" AND kind IN ({','.join('?' * len(kinds))})", sorted(kinds)
    if exclude:
        return f" AND kind NOT IN ({','.join('?' * len(exclude))})", sorted(exclude)
    return "", []


def claim_next(conn: sqlite3.Connection, now: datetime | None = None, kinds: frozenset[str] | None = None,
               exclude: frozenset[str] | None = None) -> sqlite3.Row | None:
    """Holt atomar den ältesten fälligen Job (optional nur bestimmte Arten) und markiert ihn als laufend."""
    lane, args = _lane_sql(kinds, exclude)
    return conn.execute(
        "UPDATE jobs SET status = ?, attempts = attempts + 1 "
        f"WHERE id = (SELECT id FROM jobs WHERE status = ? AND run_at <= ?{lane} ORDER BY run_at, id LIMIT 1) "
        "RETURNING *",
        (RUNNING, PENDING, iso(now or utcnow()), *args),
    ).fetchone()


def complete(conn: sqlite3.Connection, job_id: int) -> None:
    conn.execute("UPDATE jobs SET status = ?, last_error = NULL WHERE id = ?", (DONE, job_id))


def fail(
    conn: sqlite3.Connection,
    job: sqlite3.Row,
    error: str,
    max_attempts: int = 5,
    backoff_base_s: float = 30,
    now: datetime | None = None,
) -> str:
    """Plant den nächsten Versuch (30 s, 60 s, 120 s, ...) oder markiert den Job als tot."""
    if job["attempts"] >= max_attempts:
        conn.execute("UPDATE jobs SET status = ?, last_error = ? WHERE id = ?", (DEAD, error[:2000], job["id"]))
        return DEAD
    delay = backoff_base_s * (2 ** (job["attempts"] - 1))
    run_at = (now or utcnow()) + timedelta(seconds=delay)
    conn.execute(
        "UPDATE jobs SET status = ?, last_error = ?, run_at = ? WHERE id = ?",
        (PENDING, error[:2000], iso(run_at), job["id"]),
    )
    return PENDING


def recover_running(conn: sqlite3.Connection) -> int:
    """Nach einem Absturz: hängengebliebene Jobs wieder freigeben."""
    return conn.execute("UPDATE jobs SET status = ? WHERE status = ?", (PENDING, RUNNING)).rowcount


async def run_one(
    conn: sqlite3.Connection,
    handlers: dict[str, Handler],
    max_attempts: int = 5,
    backoff_base_s: float = 30,
    kinds: frozenset[str] | None = None,
    exclude: frozenset[str] | None = None,
    timeout_s: float | None = None,
) -> bool:
    job = claim_next(conn, kinds=kinds, exclude=exclude)
    if job is None:
        return False
    handler = handlers.get(job["kind"])
    try:
        if handler is None:
            raise LookupError(f"kein Handler für Job-Art {job['kind']}")
        result = handler(json.loads(job["payload"] or "{}"))
        if asyncio.iscoroutine(result):
            try:  # ein hängender Job (z. B. nach dem Ruhezustand) darf die Warteschlange nicht blockieren
                await asyncio.wait_for(result, timeout_s)
            except TimeoutError:
                raise TimeoutError(f"Job lief länger als {timeout_s:.0f} s") from None
        complete(conn, job["id"])
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        state = fail(conn, job, error, max_attempts, backoff_base_s)
        if state == DEAD and (cleanup := ON_DEAD.get(job["kind"])):
            try:
                cleanup(conn, json.loads(job["payload"] or "{}"), error)
            except Exception:
                log.exception("on_dead_failed", extra={"job_id": job["id"], "kind": job["kind"]})
        log.warning("job_failed", extra={"job_id": job["id"], "kind": job["kind"], "state": state})
    return True


async def worker(
    conn: sqlite3.Connection,
    handlers: dict[str, Handler],
    poll_interval_s: float = 2,
    max_attempts: int = 5,
    backoff_base_s: float = 30,
    stop_event: asyncio.Event | None = None,
    kinds: frozenset[str] | None = None,
    exclude: frozenset[str] | None = None,
    timeout_s: float | None = None,
    recover: bool = True,
) -> None:
    """Arbeitet fällige Jobs ab; mit kinds/exclude als eigene Spur (mehrere Worker parallel, dann recover=False)."""
    if recover:
        recover_running(conn)
    while not (stop_event and stop_event.is_set()):
        worked = await run_one(conn, handlers, max_attempts, backoff_base_s, kinds, exclude, timeout_s)
        if not worked:
            await asyncio.sleep(poll_interval_s)
