import json
import os
import time
from datetime import UTC, datetime

import pytest

from clips.campaigns import details, extract
from clips.campaigns import jobs as campaign_jobs
from clips.core import tools
from clips.core.telegram import handle_callback, handle_text
from clips.editor.llm import LLM
from clips.ingest import inbox
from clips.rights import registry

from test_campaigns import flight_page
from test_editor import FakeClient

CAMP = {"id": "abc", "name": "$$8,000 Expedia x IShowSpeed Campaign", "description": "Content must be from IShowSpeed's Stream 11.6.26.",
        "organization": {"name": "Reach"}, "status": "active", "requiresApplication": False,
        "configuration": {"budget": 800000, "type": "cpm", "payoutModel": [
            {"platform": "tiktok", "rate": 100, "minPayout": 1000, "maxPayout": 50000},
            {"platform": "youtube", "rate": 100, "minPayout": 1000, "maxPayout": 50000}]},
        "metrics": {"budgetSpentCents": 54008}, "briefCounts": {"contentRules": 0, "creatorRequirements": 0, "references": 3}}

RULES = {"streamer": [{"name": "IShowSpeed", "plattform": "youtube", "login": "ishowspeed"}], "quelle": "kampagnen_footage",
         "sprachen": ["en"], "pflicht_hashtags": ["#Expedia"], "credit_text": None, "pflicht_beschreibung": None,
         "footage_von": "2026-11-06", "footage_bis": "2026-11-06", "kampagnenende": None, "verbote": ["other_streams"],
         "ki_verboten": False, "publikum_vorgabe": None, "mindest_views": None, "einreichungsfrist_minuten": None,
         "externe_regeln_url": None, "offene_fragen": [], "zusammenfassung": "Nur Material aus dem Stream vom 6.11."}


def _campaign(conn):
    return conn.execute("INSERT INTO campaigns (source, external_id, title, url, status) VALUES "
                        "('content_rewards','abc','Expedia','https://contentrewards.com/c/campaigns/abc','seen')").lastrowid


@pytest.fixture
def page(monkeypatch):
    det = {"url": "https://contentrewards.com/c/campaigns/abc",
           "structured": details.parse_content_rewards(flight_page("7:" + json.dumps({"campaign": CAMP}, separators=(",", ":")))),
           "text": ""}
    monkeypatch.setattr(details, "fetch", lambda url, client=None: det)
    return det


def test_parse_detail_page():
    d = details.parse_content_rewards(flight_page("7:" + json.dumps({"x": CAMP}, separators=(",", ":"))))
    assert d["name"] == "$8,000 Expedia x IShowSpeed Campaign" and d["platforms"] == ["tiktok", "youtube"]
    assert d["payouts"]["tiktok"] == {"rate_per_1k_usd": 1.0, "min_payout_usd": 10.0, "max_payout_usd": 500.0}
    assert d["budget_left_usd"] == 7459.92 and d["hidden_until_join"]["references"] == 3


def test_join_button_extracts_and_activate_button_confirms(conn, cfg, page):
    registry.add_streamer(conn, "youtube", "ishowspeed", "IShowSpeed", status="watch")
    cid = _campaign(conn)
    assert "lese jetzt die Regeln" in handle_callback(conn, f"join:camp:{cid}")
    assert conn.execute("SELECT 1 FROM jobs WHERE kind = 'campaigns.extract'").fetchone()
    text, buttons = campaign_jobs.run_extract(conn, cfg, LLM(conn, cfg, FakeClient([RULES])), cid)
    assert "1.00 $/1.000" in text and "data/inbox/kampagne-" in text and buttons[0] == ("Aktivieren", f"activate:camp:{cid}")
    perm = conn.execute("SELECT * FROM permissions WHERE campaign_id = ?", (cid,)).fetchone()
    assert json.loads(perm["ingest_modes"]) == ["local_file"] and json.loads(perm["target_platforms"]) == ["tiktok", "youtube"]
    assert perm["footage_from"] < "2026-11-06T00:00:01Z" < perm["footage_until"] and perm["confirmed_by_owner_at"] is None
    assert perm["evidence_path"] and json.loads(open(perm["evidence_path"]).read())["rules"]["quelle"] == "kampagnen_footage"
    assert "ist aktiv" in handle_callback(conn, f"activate:camp:{cid}")
    assert conn.execute("SELECT status FROM campaigns WHERE id = ?", (cid,)).fetchone()[0] == "active"


def test_questions_then_answer_by_text(conn, cfg, page):
    cid = _campaign(conn)
    unknown = {**RULES, "streamer": [{"name": "Speedy", "plattform": "unbekannt", "login": None}]}
    text, buttons = campaign_jobs.run_extract(conn, cfg, LLM(conn, cfg, FakeClient([unknown])), cid)
    assert "Speedy" in text and "Antworte einfach hier" in text and buttons == []
    assert extract.awaiting(conn) == cid
    reply, target = handle_text(conn, "Das ist youtube:ishowspeed")
    assert target == cid and "neu ein" in reply
    extras = json.loads(conn.execute("SELECT extra_rules FROM campaigns WHERE id = ?", (cid,)).fetchone()[0])
    assert extras[0]["text"] == "Das ist youtube:ishowspeed"
    fc = FakeClient([RULES])
    text, buttons = campaign_jobs.run_extract(conn, cfg, LLM(conn, cfg, fc), cid)
    sent = json.loads(fc.calls[0]["messages"][0]["content"][0]["text"])
    assert sent["zusaetzliche_regeln_von_andy"] == ["Das ist youtube:ishowspeed"] and buttons
    assert extract.awaiting(conn) is None


def test_rerun_replaces_old_draft_and_discard(conn, cfg, page):
    registry.add_streamer(conn, "youtube", "ishowspeed", "IShowSpeed", status="watch")
    cid = _campaign(conn)
    campaign_jobs.run_extract(conn, cfg, LLM(conn, cfg, FakeClient([RULES])), cid)
    campaign_jobs.run_extract(conn, cfg, LLM(conn, cfg, FakeClient([RULES])), cid)
    live = conn.execute("SELECT COUNT(*) FROM permissions WHERE campaign_id = ? AND revoked_at IS NULL", (cid,)).fetchone()[0]
    assert live == 1
    assert "verworfen" in handle_callback(conn, f"discard:camp:{cid}")
    assert "nichts zu aktivieren" in handle_callback(conn, f"activate:camp:{cid}")


def test_free_text_without_waiting_campaign(conn):
    assert handle_text(conn, "hallo")[1] is None


def test_inbox_registers_footage_and_finds_moments(conn, cfg, page, tmp_path):
    try:
        ff = tools.ffmpeg(cfg)
    except tools.ToolError:
        pytest.skip("ffmpeg fehlt")
    registry.add_streamer(conn, "youtube", "ishowspeed", "IShowSpeed", status="watch")
    cid = _campaign(conn)
    campaign_jobs.run_extract(conn, cfg, LLM(conn, cfg, FakeClient([RULES])), cid)
    handle_callback(conn, f"activate:camp:{cid}")
    assert inbox.scan(conn, cfg) == []  # Ordner wird angelegt
    folder = inbox.root(cfg) / f"kampagne-{cid}"
    clip = folder / "speed.mp4"
    tools.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:size=64x36:rate=5:duration=480",
               "-f", "lavfi", "-i", "sine=frequency=300:duration=480,volume='if(between(t,240,244)+between(t,400,404),1.0,0.03)':eval=frame",
               "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(clip)])
    os.utime(clip, (time.time() - 120, time.time() - 120))
    [msg] = inbox.scan(conn, cfg)
    assert "speed.mp4" in msg
    stream = conn.execute("SELECT * FROM streams WHERE ingest_mode = 'local_file'").fetchone()
    assert stream["game"].startswith("Kampagne") and stream["started_at"].startswith("2026-11-06")
    peaks = [r["peak_t"] - datetime.fromisoformat(stream["started_at"].replace("Z", "+00:00")).timestamp()
             for r in conn.execute("SELECT peak_t FROM candidates WHERE stream_id = ?", (stream["id"],))]
    assert any(abs(p - 241) < 6 for p in peaks) and any(abs(p - 401) < 6 for p in peaks)
    assert inbox.scan(conn, cfg) == []  # nicht doppelt


def test_transcript_scan_finds_moments_from_text(conn, cfg, monkeypatch, tmp_path):
    from clips.ingest import local_file, transcript_scan

    try:
        ff = tools.ffmpeg(cfg)
    except tools.ToolError:
        pytest.skip("ffmpeg fehlt")
    sid = registry.add_streamer(conn, "youtube", "ishowspeed", "IShowSpeed", status="watch")
    src = tmp_path / "speed.mp4"
    tools.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:size=64x36:rate=5:duration=700",
               "-f", "lavfi", "-i", "sine=frequency=300:duration=700", "-c:v", "libx264", "-preset", "ultrafast",
               "-c:a", "aac", "-shortest", str(src)])
    stream_id = local_file.register(conn, cfg, sid, src, datetime(2026, 11, 6, 12, tzinfo=UTC))
    chunks = []

    def fake_transcribe(conn, cfg, wav, lang, seconds, http):
        chunks.append(round(seconds))
        return {"text": "", "words": [{"w": "NO", "s": 1.0, "e": 1.2}, {"w": "WAY", "s": 1.3, "e": 1.5},
                                      {"w": "bro", "s": 9.0, "e": 9.2}]}

    monkeypatch.setattr(transcript_scan.asr, "transcribe", fake_transcribe)
    answers = [{"momente": [{"sekunde": 300, "score": 85, "grund": "Lachflash"},
                            {"sekunde": 120, "score": 40, "grund": "zu schwach"}]},
               {"momente": [{"sekunde": 50, "score": 70, "grund": "Rage"}]}]
    llm = LLM(conn, cfg, FakeClient(answers))
    cands = transcript_scan.scan(conn, cfg, llm, stream_id, http=None)
    assert chunks == [600, 100]
    start = datetime(2026, 11, 6, 12, tzinfo=UTC).timestamp()
    rows = conn.execute("SELECT peak_t, signals_json FROM candidates ORDER BY fused_score DESC").fetchall()
    assert len(cands) == 2 and [r["peak_t"] - start for r in rows] == [300, 650]
    assert json.loads(rows[0]["signals_json"])["grund"] == "Lachflash"
    assert transcript_scan.lines([{"w": "a", "s": 0.0}, {"w": "b", "s": 2.0}, {"w": "c", "s": 7.5}]) == ["[0] a b", "[7] c"]
