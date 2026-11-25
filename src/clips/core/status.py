"""Texte für /status, /rights und den Tagesbericht (rein, ohne Telegram – testbar)."""

from __future__ import annotations

import json
import sqlite3
from zoneinfo import ZoneInfo

from clips.core import costs, flags
from clips.core.config import Config
from clips.core.kinds import MODE_AUTO_FLAG
from clips.core.db import parse_iso, utcnow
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
        f"Kosten heute: {spent:.2f} € von {costs.daily_limit(cfg):.2f} €",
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


PLATFORM_SHORT = {"youtube": "YT", "instagram": "IG", "tiktok": "TT", "x": "X"}


def ready_lines(conn: sqlite3.Connection, cfg: Config) -> list[str]:
    """Freigegebene Clips mit geplanten Posts (Andy, 19.11.: wie viele, welche, wann)."""
    tz = ZoneInfo(cfg.timezone)
    rows = conn.execute(
        "SELECT p.clip_id, p.platform, p.scheduled_at, s.display_name, c.hook_text FROM posts p "
        "JOIN clips c ON c.id = p.clip_id JOIN candidates k ON k.id = c.candidate_id "
        "JOIN streams st ON st.id = k.stream_id JOIN streamers s ON s.id = st.streamer_id "
        "WHERE p.status = 'scheduled' ORDER BY p.scheduled_at, p.id").fetchall()
    if not rows:
        return ["📦 Bereit zum Posten: keine Clips eingeplant"]
    by_clip: dict[int, list[sqlite3.Row]] = {}
    for r in rows:
        by_clip.setdefault(r["clip_id"], []).append(r)
    out = [f"📦 Bereit zum Posten: {len(by_clip)} Clip(s), {len(rows)} Post(s)"]
    for cid, posts in by_clip.items():
        when = ", ".join(f"{PLATFORM_SHORT.get(p['platform'], p['platform'])} "
                         f"{parse_iso(p['scheduled_at']).astimezone(tz):%d.%m. %H:%M}" for p in posts)
        hook = f" „{posts[0]['hook_text'][:40]}“" if posts[0]["hook_text"] else ""
        out.append(f"• Clip {cid} ({posts[0]['display_name']}){hook}: {when}")
    return out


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
    by_camp: dict[int, dict] = {}  # eine Zeile je Kampagne, sonst sprengt #332 (17 Streamer) das Telegram-Limit
    for r in live_camps:
        c = by_camp.setdefault(r["id"], {"title": r["title"][:40], "live": [], "off": []})
        if r["mode"]:
            viewers = f"{r['viewers'] or 0:,}".replace(",", ".")
            c["live"].append(f"{r['login']} 🔴 {viewers}, wird aufgenommen")
        elif r["viewers"] is not None:
            c["live"].append(f"{r['login']} 🔴 nicht aufgenommen")
        else:
            c["off"].append(r["login"])
    for cid, c in by_camp.items():
        if not c["live"]:
            who = c["off"][0] if len(c["off"]) == 1 else f"{len(c['off'])} Streamer"
            lines.append(f"• #{cid} {c['title']} – {who} (offline)")
        else:
            rest = f"; {len(c['off'])} offline" if c["off"] else ""
            lines.append(f"• #{cid} {c['title']} – {', '.join(c['live'])}{rest}")
    cands = {r[0]: r[1] for r in conn.execute(
        "SELECT status, COUNT(*) FROM candidates WHERE created_at >= ? GROUP BY status", (since,))}
    posts = {r[0]: r[1] for r in conn.execute(
        "SELECT status, COUNT(*) FROM posts WHERE COALESCE(posted_at, scheduled_at) >= ? GROUP BY status", (since,))}
    lines.append(
        f"Seit dem letzten Update: {sum(cands.values())} Kandidaten "
        f"(Vorfilter raus {cands.get('rejected_prefilter', 0)}, Redaktion raus {cands.get('rejected_chief', 0)}, "
        f"Gate/Rechte raus {cands.get('rejected_gate', 0) + cands.get('rejected_rights', 0)}, "
        f"kein Material {cands.get('rejected_media', 0) + cands.get('failed', 0)}), "
        f"{_since_count(conn, 'SELECT COUNT(*) FROM clips WHERE created_at >= ?', since)} Clips, "
        f"{posts.get('posted', 0)} Posts, {posts.get('failed', 0)} fehlgeschlagen, "
        f"{_since_count(conn, 'SELECT COUNT(*) FROM comment_replies WHERE created_at >= ?', since)} Kommentare bearbeitet")
    done = _since_count(conn, "SELECT COUNT(*) FROM jobs WHERE status = 'done' AND run_at >= ?", since)
    dead = _since_count(conn, "SELECT COUNT(*) FROM jobs WHERE status = 'dead' AND run_at >= ?", since)
    lines.append(f"Jobs erledigt: {done}, abgebrochen: {dead}")
    lines.append(f"Kosten heute: {costs.spent_today_eur(conn, cfg):.2f} € von {costs.daily_limit(cfg):.2f} €")
    lines += ready_lines(conn, cfg)
    important = hindrances(conn, cfg, since)
    waiting = conn.execute("SELECT COUNT(*) FROM clips WHERE gate_passed = 1 AND approved_by IS NULL").fetchone()[0]
    if waiting:
        important.append(f"{waiting} Clip(s) warten auf deine Freigabe")
    open_subs = conn.execute("SELECT COUNT(*) FROM submissions WHERE status = 'open'").fetchone()[0]
    if open_subs:
        important.append(f"{open_subs} Einreichung(en) offen")
    if flags.is_set(conn, flags.STOP) or flags.is_set(conn, flags.PAUSE):
        important.append("Posten ist angehalten (/stop oder /pause)")
    free = free_pct(cfg.data_path)
    if free < 10:
        important.append(f"Speicher knapp: {free:.0f} % frei")
    if important:
        lines.append("⚠️ Hindernisse / zu tun:")
        lines += [f"• {x}" for x in important]
    else:
        lines.append("✅ Keine Hindernisse")
    return "\n".join(lines)


def hindrances(conn: sqlite3.Connection, cfg: Config, since: str) -> list[str]:
    """Was Clips gerade verhindert – nur Datenbank, keine KI-Kosten (Andy, 19.11.)."""
    from clips.editor.pipeline import chief_calls_today

    out = []
    dead = conn.execute("SELECT kind, substr(COALESCE(last_error, '?'), 1, instr(COALESCE(last_error, '?') || ':', ':') - 1) "
                        "AS err, COUNT(*) n FROM jobs WHERE status = 'dead' AND run_at >= ? GROUP BY 1, 2 "
                        "ORDER BY n DESC LIMIT 4", (since,)).fetchall()
    for r in dead:
        hint = " (weder im Puffer noch im VOD)" if r["err"] == "MediaMissing" else ""
        out.append(f"{r['n']}× Job {r['kind']} abgebrochen: {r['err']}{hint}")
    fails: dict[str, int] = {}
    for (gj,) in conn.execute("SELECT gate_json FROM clips WHERE gate_passed = 0 AND created_at >= ?", (since,)):
        for c in json.loads(gj or "{}").get("checks", []):
            if c["result"] == "fail":
                fails[c["name"]] = fails.get(c["name"], 0) + 1
    if fails:
        out.append("Gate gestoppt: " + ", ".join(f"{k} {v}×" for k, v in sorted(fails.items(), key=lambda x: -x[1])))
    budget = conn.execute("SELECT COUNT(*) FROM candidates WHERE status = 'skipped_budget' AND created_at >= ?",
                          (since,)).fetchone()[0]
    if budget:
        out.append(f"{budget} Kandidaten wegen Budget/Tageslimit übersprungen")
    if chief_calls_today(conn, cfg) >= costs.chief_call_cap(cfg):
        out.append(f"Chefredakteur-Tageslimit ({costs.chief_call_cap(cfg)}) erreicht")
    spent = costs.spent_today_eur(conn, cfg)
    if spent >= 0.9 * costs.daily_limit(cfg):
        out.append(f"KI-Kosten fast am Limit ({spent:.2f} €)")
    for r in conn.execute("SELECT error, COUNT(*) n FROM posts WHERE status = 'failed' AND "
                          "COALESCE(posted_at, scheduled_at) >= ? GROUP BY error LIMIT 3", (since,)):
        out.append(f"{r['n']} Post(s) fehlgeschlagen: {(r['error'] or '?')[:80]}")
    stuck = conn.execute("SELECT COUNT(*) FROM candidates WHERE status = 'new' AND created_at < strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-1 hour') "
                         "AND created_at >= strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-1 day')").fetchone()[0]
    if stuck:
        out.append(f"{stuck} Kandidaten hängen seit über 1 h in der Warteschlange")
    for r in conn.execute("SELECT id, title, ends_at FROM campaigns WHERE status = 'active' AND ends_at IS NOT NULL "
                          "AND ends_at <= strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '+2 days')"):
        out.append(f"Kampagne #{r['id']} {r['title'][:30]} endet {r['ends_at'][:10]}")
    for r in conn.execute("SELECT id, title FROM campaigns c WHERE status = 'active' AND NOT EXISTS (SELECT 1 FROM "
                          "permissions p WHERE p.campaign_id = c.id AND p.revoked_at IS NULL "
                          "AND p.confirmed_by_owner_at IS NOT NULL)"):
        out.append(f"Kampagne #{r['id']} {r['title'][:30]} ohne bestätigte Erlaubnis – wird nicht geclippt")
    return out


def make_report_handlers(conn: sqlite3.Connection, cfg: Config, notify) -> dict:
    from datetime import timedelta

    from clips.core import jobs
    from clips.core.db import iso

    async def handler(payload: dict) -> None:
        now = utcnow()
        # nur einen Folgejob: bei Wiederholung nach Fehler (z. B. Text zu lang) sonst je Versuch ein weiterer
        if not conn.execute("SELECT 1 FROM jobs WHERE kind = ? AND status = 'pending'", (REPORT_JOB,)).fetchone():
            jobs.enqueue(conn, REPORT_JOB, {"since": iso(now)}, run_at=now + timedelta(hours=REPORT_EVERY_H))
        text = report_text(conn, cfg, payload.get("since") or iso(now - timedelta(hours=REPORT_EVERY_H)))
        await notify(text if len(text) <= 4000 else text[:3990] + "\n…", [])  # Telegram: max. 4096 Zeichen

    return {REPORT_JOB: handler}


def schedule_report(conn: sqlite3.Connection) -> None:
    from datetime import timedelta

    from clips.core import jobs
    from clips.core.db import iso

    if not conn.execute("SELECT 1 FROM jobs WHERE kind = ? AND status = 'pending'", (REPORT_JOB,)).fetchone():
        jobs.enqueue(conn, REPORT_JOB, {"since": iso(utcnow() - timedelta(hours=REPORT_EVERY_H))},
                     run_at=utcnow() + timedelta(minutes=1))
