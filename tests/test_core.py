import logging
from datetime import UTC, date, datetime, timedelta

from clips.core import costs, flags, jobs
from clips.core.db import open_db
from clips.core.logs import JsonFormatter
from clips.core.telegram import RELEASE_STOP, handle_callback, handle_command


# ---------------------------------------------------------------- Notbremse (R7)


def test_stop_survives_restart(db_path, cfg):
    c1 = open_db(db_path)
    text, _ = handle_command(c1, cfg, "stop")
    assert "NOTBREMSE" in text
    c1.close()
    c2 = open_db(db_path)  # „Neustart“
    assert not flags.posting_allowed(c2)
    c2.close()


def test_resume_does_not_release_stop_without_button(conn, cfg):
    handle_command(conn, cfg, "stop")
    text, buttons = handle_command(conn, cfg, "resume")
    assert buttons == [("Notbremse lösen", RELEASE_STOP)]
    assert not flags.posting_allowed(conn)
    handle_callback(conn, RELEASE_STOP)
    assert flags.posting_allowed(conn)


def test_pause_and_resume(conn, cfg):
    assert flags.posting_allowed(conn)
    handle_command(conn, cfg, "pause")
    assert not flags.posting_allowed(conn)
    handle_command(conn, cfg, "resume")
    assert flags.posting_allowed(conn)


def test_posting_allowed_fails_closed(conn):
    conn.execute("DROP TABLE flags")
    assert not flags.posting_allowed(conn)


def test_status_and_rights_texts(conn, cfg):
    assert "Posten: erlaubt" in handle_command(conn, cfg, "status")[0]
    assert "Erlaubnisse: 0" in handle_command(conn, cfg, "rights")[0]


def test_callback_confirm_permission(conn):
    from clips.rights import registry

    sid = registry.add_streamer(conn, "twitch", "abc")
    pid = registry.add_permission(conn, sid, "direct_written", ["tiktok"], ["de"], ["official"],
                                  evidence_url="https://example.org")
    assert "aktiv" in handle_callback(conn, f"confirm:perm:{pid}")
    assert "nicht bestätigt" in handle_callback(conn, f"confirm:perm:{pid}")
    assert handle_callback(conn, "quatsch") == "Unbekannter Knopf."


# ---------------------------------------------------------------- Jobs


async def test_job_retries_then_dead(conn):
    calls = []

    def boom(payload):
        calls.append(payload)
        raise RuntimeError("kaputt")

    jid = jobs.enqueue(conn, "boom", {"n": 1})
    for _ in range(5):
        conn.execute("UPDATE jobs SET run_at = '2000-01-01T00:00:00Z' WHERE id = ?", (jid,))
        assert await jobs.run_one(conn, {"boom": boom}, max_attempts=5, backoff_base_s=30)
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (jid,)).fetchone()
    assert row["status"] == jobs.DEAD and row["attempts"] == 5 and len(calls) == 5
    assert not await jobs.run_one(conn, {"boom": boom})


def test_backoff_grows(conn):
    now = datetime(2026, 11, 20, tzinfo=UTC)
    jid = jobs.enqueue(conn, "x", run_at=now)
    job = jobs.claim_next(conn, now)
    jobs.fail(conn, job, "e", now=now)
    job = conn.execute("SELECT * FROM jobs WHERE id = ?", (jid,)).fetchone()
    assert job["run_at"] == "2026-11-20T00:00:30Z"
    job = jobs.claim_next(conn, now + timedelta(seconds=31))
    jobs.fail(conn, job, "e", now=now)
    assert conn.execute("SELECT run_at FROM jobs WHERE id = ?", (jid,)).fetchone()[0] == "2026-11-20T00:01:00Z"


async def test_job_success_and_async_handler(conn):
    seen = []

    async def ok(payload):
        seen.append(payload["v"])

    jobs.enqueue(conn, "ok", {"v": 7})
    assert await jobs.run_one(conn, {"ok": ok})
    assert seen == [7]
    assert conn.execute("SELECT status FROM jobs").fetchone()[0] == jobs.DONE


def test_recover_running(conn):
    jobs.enqueue(conn, "x")
    jobs.claim_next(conn)
    assert jobs.recover_running(conn) == 1


# ---------------------------------------------------------------- Kosten (R9)


def test_claude_prices():
    assert costs.claude_usd("claude-sonnet-5-5", 1_000_000, 0) == 2.0
    assert costs.claude_usd("claude-sonnet-5-5", 0, 1_000_000) == 10.0
    assert costs.claude_usd("claude-haiku-5-5", 100_000, 0) == 0.01
    assert round(costs.claude_usd("claude-haiku-5-5", 200_000, 0), 6) == 0.1  # Langprompt-Preis


def test_opus_not_allowed():
    import pytest

    with pytest.raises(costs.ModelNotAllowed):
        costs.claude_usd("claude-opus-5-5", 1, 1)


def test_groq_min_billing():
    assert costs.groq_usd("whisper-large-v3-turbo", 1) == costs.groq_usd("whisper-large-v3-turbo", 10)
    assert round(costs.groq_usd("whisper-large-v3-turbo", 3600), 4) == 0.04


def test_budget_brake(conn, cfg):
    cfg.costs.boost_limit_eur = None  # befristete Erhöhung aus config.yaml hier ausblenden
    now = datetime(2026, 11, 20, 12, tzinfo=UTC)
    assert costs.may_spend(conn, cfg, "chief", now)
    limit = cfg.costs.daily_limit_eur
    costs.record(conn, cfg, "claude-sonnet-5-5", "chief", usd=limit / cfg.costs.usd_to_eur, at=now)
    assert not costs.may_spend(conn, cfg, "chief", now)
    assert costs.may_spend(conn, cfg, "prefilter", now)
    costs.record(conn, cfg, "claude-haiku-5-5", "prefilter", usd=(limit * 0.5 + 0.01) / cfg.costs.usd_to_eur, at=now)
    assert not costs.may_spend(conn, cfg, "prefilter", now)
    assert costs.may_spend(conn, cfg, "chief", now + timedelta(days=1))  # neuer Tag


def test_usage_object_recorded(conn, cfg):
    class U:
        input_tokens, output_tokens, cache_read_input_tokens, cache_creation_input_tokens = 1000, 500, 0, 0

    eur = costs.record_claude_usage(conn, cfg, "claude-haiku-5-5", "prefilter", U())
    assert eur > 0 and conn.execute("SELECT COUNT(*) FROM costs").fetchone()[0] == 1


# ---------------------------------------------------------------- Logs (R6)


def test_secrets_redacted(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:GEHEIM-TOKEN")
    rec = logging.LogRecord("t", logging.INFO, "", 0, "url https://api/bot123456:GEHEIM-TOKEN/x", (), None)
    out = JsonFormatter().format(rec)
    assert "GEHEIM" not in out and "***" in out


def test_cli_has_all_command_groups():
    from typer.testing import CliRunner

    from clips.cli import app

    out = CliRunner().invoke(app, ["--help"]).output
    for group in ("rights", "campaigns", "twitch", "ingest", "service", "accounts", "discovery", "carousel"):
        assert group in out, group


def test_carousel_decision_once(conn):
    conn.execute("INSERT INTO carousels (slug, lang, dir, caption, created_at) VALUES ('launch','de','/x','c','2026-11-18T00:00:00Z')")
    assert "freigegeben" in handle_callback(conn, "approve:carousel:1")
    assert "schon entschieden" in handle_callback(conn, "reject:carousel:1")
    assert "nicht gefunden" in handle_callback(conn, "approve:carousel:9")


async def test_reminder_job_sends_text(conn):
    from datetime import UTC, datetime

    from clips.core import reminders

    jid = reminders.add(conn, datetime(2026, 12, 2, 9, 0, tzinfo=UTC), "Regeln neu bewerten")
    assert conn.execute("SELECT run_at FROM jobs WHERE id = ?", (jid,)).fetchone()[0].startswith("2026-12-02T09:00")
    sent = []

    async def notify(text, buttons):
        sent.append(text)

    await reminders.make_handlers(notify)[reminders.JOB]({"text": "Regeln neu bewerten"})
    assert sent == ["Erinnerung: Regeln neu bewerten"]


def test_status_report_without_llm(conn, cfg):
    from clips.core import status
    from clips.core.db import iso, utcnow

    conn.execute("INSERT INTO campaigns (source, external_id, title, url, status) VALUES ('content_rewards', 'x', 'Lacy Pool', 'u', 'active')")
    text = status.report_text(conn, cfg, iso(utcnow()))
    assert text.startswith("📊 Update") and "Kosten heute" in text and "Jobs erledigt" in text
    assert "📦 Bereit zum Posten: keine Clips eingeplant" in text


def test_report_lists_ready_clips(conn, cfg):
    from clips.core import status
    from clips.editor.jobs import candidate_dead

    conn.execute("INSERT INTO streamers (id, display_name, login, platform) VALUES (1, 'Lacy', 'lacy', 'twitch')")
    conn.execute("INSERT INTO streams (id, streamer_id, platform) VALUES (1, 1, 'twitch')")
    conn.execute("INSERT INTO candidates (id, stream_id, status) VALUES (1, 1, 'new'), (2, 1, 'rendered')")
    conn.execute("INSERT INTO clips (id, candidate_id, hook_text) VALUES (5, 2, 'WILD JUMP')")
    conn.execute("INSERT INTO posts (clip_id, platform, scheduled_at, status, idempotency_key) VALUES "
                 "(5, 'tiktok', '2026-11-19T12:10:00Z', 'scheduled', 'a'), (5, 'youtube', '2026-11-19T12:01:00Z', 'scheduled', 'b')")
    lines = status.ready_lines(conn, cfg)
    assert lines[0] == "📦 Bereit zum Posten: 1 Clip(s), 2 Post(s)"
    assert lines[1].startswith("• Clip 5 (Lacy) „WILD JUMP“: YT ") and ", TT " in lines[1]
    candidate_dead(conn, {"candidate_id": 1}, "MediaMissing: VOD nur für Abonnenten")
    assert conn.execute("SELECT status FROM candidates WHERE id = 1").fetchone()[0] == "rejected_media"


async def test_dead_job_runs_cleanup(conn):
    seen = []
    jobs.ON_DEAD["boom2"] = lambda c, payload, err: seen.append((payload["n"], err))

    def boom(payload):
        raise RuntimeError("weg")

    jid = jobs.enqueue(conn, "boom2", {"n": 3})
    try:
        for _ in range(2):
            conn.execute("UPDATE jobs SET run_at = '2000-01-01T00:00:00Z' WHERE id = ?", (jid,))
            await jobs.run_one(conn, {"boom2": boom}, max_attempts=2)
    finally:
        jobs.ON_DEAD.pop("boom2")
    assert seen == [(3, "RuntimeError: weg")]


def test_budget_boost_expires(cfg):
    cfg.costs.boost_limit_eur, cfg.costs.boost_until = 10.0, date(2026, 11, 21)
    assert costs.daily_limit(cfg, datetime(2026, 11, 21, 22, tzinfo=UTC)) == 10.0  # 23 Uhr Ortszeit, noch drin
    assert costs.daily_limit(cfg, datetime(2026, 11, 21, 23, 30, tzinfo=UTC)) == cfg.costs.daily_limit_eur
    assert costs.chief_call_cap(cfg, datetime(2026, 11, 20, 12, tzinfo=UTC)) > cfg.editor.max_chief_calls_per_day


async def test_job_lanes_and_timeout(conn):
    import asyncio

    async def hang(_payload):
        await asyncio.sleep(5)

    ran = []
    handlers = {"editor.candidate": hang, "ingest.sync": lambda p: ran.append("sync")}
    jobs.enqueue(conn, "editor.candidate", {"candidate_id": 1}, datetime(2026, 1, 1, tzinfo=UTC))
    jobs.enqueue(conn, "ingest.sync", {})
    heavy = frozenset({"editor.candidate"})
    assert await jobs.run_one(conn, handlers, exclude=heavy)  # leichte Spur überspringt den älteren Redaktions-Job
    assert ran == ["sync"]
    assert await jobs.run_one(conn, handlers, kinds=heavy, timeout_s=0.05)
    row = conn.execute("SELECT status, last_error FROM jobs WHERE kind = 'editor.candidate'").fetchone()
    assert row["status"] == "pending" and "länger als" in row["last_error"]


def test_budget_extra_and_warn_stages(conn, cfg):
    from clips.core import budget_watch, costs

    cfg.costs.boost_limit_eur = None
    cfg.costs.daily_limit_eur = 10.0
    now = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
    cfg.costs.extra_eur = {date(2026, 11, 20): 8.0}
    assert costs.daily_limit(cfg, now) == 18.0
    assert costs.daily_limit(cfg, now + timedelta(days=1)) == 10.0
    cfg.costs.extra_eur = {}
    cfg.costs.warn_at = [0.5, 0.75, 0.9, 1.0]
    assert budget_watch.due(conn, cfg, now) == []
    costs.record(conn, cfg, "claude-sonnet-5-5", "chief", usd=5.5 / cfg.costs.usd_to_eur, at=now)
    msgs = budget_watch.due(conn, cfg, now)
    assert len(msgs) == 1 and "55%" not in msgs[0] and "50%" in msgs[0]
    assert budget_watch.due(conn, cfg, now) == []  # jede Stufe nur einmal
    costs.record(conn, cfg, "claude-sonnet-5-5", "chief", usd=4.6 / cfg.costs.usd_to_eur, at=now)
    msgs = budget_watch.due(conn, cfg, now)  # 0,75 und 0,9 übersprungen, 1,0 erreicht → nur die höchste
    assert len(msgs) == 1 and "Tageslimit erreicht" in msgs[0]
    cfg.costs.extra_eur = {date(2026, 11, 20): 8.0}  # Limit erhöht → Stufen neu
    assert "50%" in budget_watch.due(conn, cfg, now)[0]
