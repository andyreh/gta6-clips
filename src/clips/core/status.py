"""Texte für /status, /rights und den Tagesbericht (rein, ohne Telegram – testbar)."""

from __future__ import annotations

import sqlite3

from clips.core import costs, flags
from clips.core.config import Config
from clips.core.kinds import MODE_AUTO_FLAG
from clips.core.db import utcnow
from clips.rights import registry


def status_text(conn: sqlite3.Connection, cfg: Config) -> str:
    stop = flags.is_set(conn, flags.STOP)
    pause = flags.is_set(conn, flags.PAUSE)
    posting = "NOTBREMSE AKTIV" if stop else ("pausiert" if pause else "erlaubt")
    jobs = {r["status"]: r["n"] for r in conn.execute("SELECT status, COUNT(*) n FROM jobs GROUP BY status")}
    spent = costs.spent_today_eur(conn, cfg)
    active = sum(1 for p in registry.list_permissions(conn) if registry.permission_state(p) == "aktiv")
    return "\n".join([
        f"Modus: {'auto' if flags.is_set(conn, MODE_AUTO_FLAG) else cfg.mode} · Posten: {posting}",
        f"Kosten heute: {spent:.2f} € von {cfg.costs.daily_limit_eur:.2f} €",
        f"Aktive Erlaubnisse: {active}",
        "Jobs: " + (", ".join(f"{k} {v}" for k, v in sorted(jobs.items())) or "keine"),
        f"Mitschnitt (recorder): {'an' if cfg.ingest.allow_recorder else 'aus'}",
    ])


def rights_text(conn: sqlite3.Connection, limit: int = 25) -> str:
    now = utcnow()
    perms = registry.list_permissions(conn)
    lines = [f"Erlaubnisse: {len(perms)}"]
    for p in perms[-limit:]:
        lines.append(
            f"#{p['id']} {p['platform']}:{p['login']} · {p['kind']} · {registry.permission_state(p, now)}"
        )
    counts = {r["status"]: r["n"] for r in conn.execute("SELECT status, COUNT(*) n FROM streamers GROUP BY status")}
    lines.append("Streamer: " + (", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "keine"))
    return "\n".join(lines)


def daily_report_text(conn: sqlite3.Connection, cfg: Config) -> str:
    posts = conn.execute(
        "SELECT COUNT(*) n FROM posts WHERE posted_at >= date('now')"
    ).fetchone()["n"]
    rejected = conn.execute(
        "SELECT COUNT(*) n FROM audit_log WHERE action LIKE 'gate.%' AND decision = 'fail' AND at >= date('now')"
    ).fetchone()["n"]
    return "\n".join([
        "Tagesbericht",
        f"Posts heute: {posts} · Gate-Ablehnungen: {rejected}",
        f"Kosten heute: {costs.spent_today_eur(conn, cfg):.2f} €",
        status_text(conn, cfg),
    ])
