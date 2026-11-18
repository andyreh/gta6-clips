"""Texte für /status, /rights und den Tagesbericht (rein, ohne Telegram – testbar)."""

from __future__ import annotations

import sqlite3
from zoneinfo import ZoneInfo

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


# ---------------------------------------------------------------- 2-Stunden-Bericht (Andy, 18.11.): nur Datenbank, keine KI-Kosten

REPORT_JOB = "status.report"
REPORT_EVERY_H = 2


def _since_count(conn: sqlite3.Connection, sql: str, since: str) -> int:
    return conn.execute(sql, (since,)).fetchone()[0]


def report_text(conn: sqlite3.Connection, cfg: Config, since: str) -> str:
    from clips.ingest.storage import free_pct

    live_camps = conn.execute(
        "SELECT c.id, c.title, s.platform, s.login, "
        "(SELECT st.viewer_count FROM streams st WHERE st.streamer_id = s.id AND st.ended_at IS NULL "
        " ORDER BY st.id DESC LIMIT 1) AS viewers, "
        "(SELECT st.ingest_mode FROM streams st WHERE st.streamer_id = s.id AND st.ended_at IS NULL "
        " ORDER BY st.id DESC LIMIT 1) AS mode "
        "FROM campaigns c JOIN permissions p ON p.campaign_id = c.id AND p.revoked_at IS NULL "
        "AND p.confirmed_by_owner_at IS NOT NULL JOIN streamers s ON s.id = p.streamer_id "
        "WHERE c.status = 'active' ORDER BY c.id").fetchall()
    lines = [f"📊 Update {utcnow().astimezone(ZoneInfo(cfg.timezone)):%H:%M} Uhr"]
    lines.append("Kampagnen aktiv:")
    for r in live_camps:
        if r["mode"]:
            viewers = f"{r['viewers'] or 0:,}".replace(",", ".")
            state = f"🔴 live, {viewers} Zuschauer, wird aufgenommen"
        elif r["viewers"] is not None:
            state = "🔴 live, nicht aufgenommen"
        else:
            state = "offline"
        lines.append(f"• #{r['id']} {r['title'][:40]} – {r['login']} ({state})")
    cands = {r[0]: r[1] for r in conn.execute(
        "SELECT status, COUNT(*) FROM candidates WHERE created_at >= ? GROUP BY status", (since,))}
    posts = {r[0]: r[1] for r in conn.execute(
        "SELECT status, COUNT(*) FROM posts WHERE COALESCE(posted_at, scheduled_at) >= ? GROUP BY status", (since,))}
    lines.append(
        f"Seit dem letzten Update: {sum(cands.values())} Kandidaten "
        f"(Vorfilter raus {cands.get('rejected_prefilter', 0)}, Redaktion raus {cands.get('rejected_chief', 0)}, "
        f"Gate/Rechte raus {cands.get('rejected_gate', 0) + cands.get('rejected_rights', 0)}), "
        f"{_since_count(conn, 'SELECT COUNT(*) FROM clips WHERE created_at >= ?', since)} Clips, "
        f"{posts.get('posted', 0)} Posts, {posts.get('failed', 0)} fehlgeschlagen, "
        f"{_since_count(conn, 'SELECT COUNT(*) FROM comment_replies WHERE created_at >= ?', since)} Kommentare bearbeitet")
    done = _since_count(conn, "SELECT COUNT(*) FROM jobs WHERE status = 'done' AND run_at >= ?", since)
    dead = _since_count(conn, "SELECT COUNT(*) FROM jobs WHERE status = 'dead' AND run_at >= ?", since)
    lines.append(f"Jobs erledigt: {done}, abgebrochen: {dead}")
    lines.append(f"Kosten heute: {costs.spent_today_eur(conn, cfg):.2f} € von {cfg.costs.daily_limit_eur:.2f} €")
    important = []
    waiting = conn.execute("SELECT COUNT(*) FROM clips WHERE gate_passed = 1 AND approved_by IS NULL").fetchone()[0]
    if waiting:
        important.append(f"{waiting} Clip(s) warten auf deine Freigabe")
    open_subs = conn.execute("SELECT COUNT(*) FROM submissions WHERE status = 'open'").fetchone()[0]
    if open_subs:
        important.append(f"{open_subs} Einreichung(en) offen")
    if flags.is_set(conn, flags.STOP) or flags.is_set(conn, flags.PAUSE):
        important.append("Posten ist angehalten (/stop oder /pause)")
    free = free_pct(cfg.data_path)
    if free < 15:
        important.append(f"Speicher knapp: {free:.0f} % frei")
    if important:
        lines.append("Wichtig: " + "; ".join(important))
    return "\n".join(lines)


def make_report_handlers(conn: sqlite3.Connection, cfg: Config, notify) -> dict:
    from datetime import timedelta

    from clips.core import jobs
    from clips.core.db import iso

    async def handler(payload: dict) -> None:
        now = utcnow()
        jobs.enqueue(conn, REPORT_JOB, {"since": iso(now)}, run_at=now + timedelta(hours=REPORT_EVERY_H))
        await notify(report_text(conn, cfg, payload.get("since") or iso(now - timedelta(hours=REPORT_EVERY_H))), [])

    return {REPORT_JOB: handler}


def schedule_report(conn: sqlite3.Connection) -> None:
    from datetime import timedelta

    from clips.core import jobs
    from clips.core.db import iso

    if not conn.execute("SELECT 1 FROM jobs WHERE kind = ? AND status = 'pending'", (REPORT_JOB,)).fetchone():
        jobs.enqueue(conn, REPORT_JOB, {"since": iso(utcnow() - timedelta(hours=REPORT_EVERY_H))},
                     run_at=utcnow() + timedelta(minutes=1))
