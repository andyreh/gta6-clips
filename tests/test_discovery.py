from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import httpx

from clips.discovery import LiveStream, outreach
from clips.discovery.kick import KickClient
from clips.discovery.run import Discovery, Fetched, process, register_logins, watchlist
from clips.discovery.twitch import TwitchClient
from clips.rights import registry

NOW = datetime(2026, 11, 19, 12, tzinfo=UTC)


def ls(login, viewers=1000, platform="twitch", lang="de", sid=None, game="Grand Theft Auto VI"):
    return LiveStream(platform=platform, stream_id=sid or f"s-{login}", user_id=f"u-{login}", login=login,
                      display_name=login.title(), title="GTA 6 Tag 1", viewer_count=viewers, language=lang,
                      started_at=NOW - timedelta(hours=1), game=game)


class Inbox:
    def __init__(self):
        self.messages = []

    async def __call__(self, text, buttons):
        self.messages.append(text)


# ---------------------------------------------------------------- API-Clients


def test_twitch_client_token_game_and_paging():
    calls = []

    def handler(req: httpx.Request):
        calls.append(req.url.path)
        if req.url.host == "id.twitch.tv":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 3600})
        assert req.headers["Client-Id"] == "cid" and req.headers["Authorization"] == "Bearer t"
        q = parse_qs(req.url.query.decode())
        if req.url.path == "/helix/games":
            return httpx.Response(200, json={"data": [{"id": "999", "name": q["name"][0]}]})
        page = q.get("after", ["0"])[0]
        s = {"id": "1", "user_id": "7", "user_login": "Abc", "user_name": "Abc", "game_name": "Grand Theft Auto VI",
             "title": "t", "viewer_count": 900 if page == "0" else 200, "language": "de",
             "started_at": "2026-11-19T00:00:00Z"}
        return httpx.Response(200, json={"data": [s], "pagination": {"cursor": "1"}})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        tw = TwitchClient("cid", "sec", http)
        assert tw.game_id("Grand Theft Auto VI") == "999"
        streams = tw.streams(game_id="999", languages=["de"], max_pages=5, stop_below_viewers=300)
    assert [s.viewer_count for s in streams] == [900, 200]  # stoppt unter 300
    assert streams[0].login == "abc" and calls.count("/oauth2/token") == 1


def test_kick_client_categories_and_livestreams():
    def handler(req: httpx.Request):
        if req.url.host == "id.kick.com":
            return httpx.Response(200, json={"access_token": "k", "token_type": "Bearer", "expires_in": ""})
        if req.url.path == "/public/v2/categories":
            return httpx.Response(200, json={"data": [{"id": 42, "name": "Grand Theft Auto VI"}, {"id": 1, "name": "GTA V"}],
                                             "pagination": {"next_cursor": ""}})
        q = parse_qs(req.url.query.decode())
        assert q["category_id"] == ["42"]
        return httpx.Response(200, json={"message": "ok", "pagination": {"next_cursor": ""}, "data": [{
            "id": "uuid-1", "broadcaster_user": {"id": 5, "username": "MonteDE"}, "channel": {"slug": "montede"},
            "title": "GTA6!", "viewer_count": 1200, "language_code": "de", "started_at": "2026-11-19T00:00:00Z",
            "category": {"id": 42, "name": "Grand Theft Auto VI"}}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        kc = KickClient("id", "sec", http)
        cats = kc.category_ids(["Grand Theft Auto VI"])
        [s] = kc.livestreams(cats)
    assert cats == [42] and s.login == "montede" and s.viewer_count == 1200 and s.platform == "kick"


def test_discovery_without_credentials_does_nothing(cfg):
    assert Discovery(cfg, None, None).fetch(["a"], set()).register == {}


# ---------------------------------------------------------------- Abgleich und Priorität


async def test_eligible_stream_notified_once_and_on_watchlist(conn, cfg):
    sid = registry.add_streamer(conn, "twitch", "bob", "Bob", status="watch")
    pid = registry.add_permission(conn, sid, "direct_written", ["tiktok"], ["de"], ["official"],
                                  evidence_url="x", valid_from=NOW - timedelta(days=1))
    registry.confirm(conn, pid)
    inbox = Inbox()
    stats = await process(conn, cfg, Fetched(register={"twitch": [ls("bob")]}), inbox, NOW)
    assert stats == {"live": 1, "eligible": 1, "outreach": 0}
    assert "LIVE + erlaubt: Bob" in inbox.messages[0]
    await process(conn, cfg, Fetched(register={"twitch": [ls("bob", viewers=2000)]}), inbox, NOW)
    assert len(inbox.messages) == 1
    [w] = watchlist(conn, 3)
    assert w["login"] == "bob" and w["eligible_permission_id"] == pid and w["ingest_mode"] == "official"
    assert w["peak_viewers"] == 2000
    assert conn.execute("SELECT platform_user_id FROM streamers WHERE id = ?", (sid,)).fetchone()[0] == "u-bob"


async def test_watch_streamer_without_permission_gets_hint_not_watchlist(conn, cfg):
    registry.add_streamer(conn, "twitch", "kaicenat", "Kai Cenat", status="watch")
    inbox = Inbox()
    await process(conn, cfg, Fetched(register={"twitch": [ls("kaicenat", lang="en")]}), inbox, NOW)
    assert "keine aktive Erlaubnis" in inbox.messages[0]
    assert watchlist(conn, 5) == []


async def test_campaign_ranks_above_direct(conn, cfg):
    a = registry.add_streamer(conn, "twitch", "direct", status="watch")
    b = registry.add_streamer(conn, "twitch", "paid", status="watch")
    cid = conn.execute("INSERT INTO campaigns (source, external_id, title, status, rate_per_1k_usd) "
                       "VALUES ('x','1','t','joined',2.0)").lastrowid
    for sid, kind, modes, extra in ((a, "direct_written", ["official"], {}),
                                    (b, "campaign", ["recorder"], {"campaign_id": cid})):
        pid = registry.add_permission(conn, sid, kind, ["tiktok"], ["en"], modes,
                                      evidence_url="x", valid_from=NOW - timedelta(days=1), **extra)
        registry.confirm(conn, pid)
    await process(conn, cfg, Fetched(register={"twitch": [ls("direct", 1000, lang="en"), ls("paid", 1000, lang="en")]}),
                  Inbox(), NOW)
    rows = watchlist(conn, 5)
    assert [r["login"] for r in rows] == ["paid", "direct"]
    assert rows[0]["ingest_mode"] == "recorder" and rows[1]["ingest_mode"] == "official"


async def test_ended_streams_marked(conn, cfg):
    sid = registry.add_streamer(conn, "twitch", "bob", status="watch")
    pid = registry.add_permission(conn, sid, "direct_written", ["tiktok"], ["de"], ["official"],
                                  evidence_url="x", valid_from=NOW - timedelta(days=1))
    registry.confirm(conn, pid)
    await process(conn, cfg, Fetched(register={"twitch": [ls("bob")]}), Inbox(), NOW)
    await process(conn, cfg, Fetched(register={"twitch": []}), Inbox(), NOW)
    assert watchlist(conn, 5) == []
    # Fehler bei Kick beendet keine Twitch-Streams
    await process(conn, cfg, Fetched(register={"twitch": [ls("bob")]}), Inbox(), NOW)
    await process(conn, cfg, Fetched(errors={"kick": "x"}), Inbox(), NOW)
    assert len(watchlist(conn, 5)) == 1


def test_register_logins_skip_blocked(conn):
    registry.add_streamer(conn, "twitch", "ok", status="watch")
    registry.add_streamer(conn, "twitch", "nope", status="blocked")
    registry.add_streamer(conn, "kick", "k1", status="watch")
    assert register_logins(conn) == (["ok"], {"k1"})


# ---------------------------------------------------------------- Outreach


async def test_outreach_candidates_and_export(conn, cfg):
    registry.add_streamer(conn, "twitch", "known", status="watch")
    streams = [ls("small", 100), ls("mid", 1500), ls("big", 9000), ls("known", 1000), ls("english", 1000, lang="en"),
               ls("kickmid", 800, platform="kick")]
    stats = await process(conn, cfg, Fetched(outreach=streams), Inbox(), NOW)
    assert stats["outreach"] == 2
    rerun = ls("rerunchan", 900).model_copy(update={"title": "[24/7] GTA RP Wiederholung"})
    await process(conn, cfg, Fetched(outreach=[rerun]), Inbox(), NOW)
    path, rows, messages = outreach.export(conn, cfg, NOW, andy_twitch="andy_clips")
    assert [r["login"] for r in rows] == ["kickmid", "mid"]  # kleinere Kanäle zuerst
    by_login = {r["login"]: messages[r["id"]] for r in rows}
    assert "Editor: andy_clips" in by_login["mid"] and "Editor" not in by_login["kickmid"]  # Kick ohne Editor-Weg
    assert by_login["mid"].startswith("Hi Mid,\n")
    text = path.read_text(encoding="utf-8")
    assert "https://www.twitch.tv/mid" in text and "twitch.tv/mid/about" in text
    assert outreach.export(conn, cfg, NOW) == (None, [], {})  # nichts doppelt
    card = outreach.telegram_card(rows[1], by_login["mid"], 2, 2)
    assert card.startswith("2/2 · <b>Mid</b>") and "<pre>Hi Mid," in card


async def test_outreach_personal_opener(conn, cfg):
    from clips.editor.llm import LLM
    from test_editor import FakeClient

    await process(conn, cfg, Fetched(outreach=[ls("mid", 1500)]), Inbox(), NOW)
    fc = FakeClient([{"saetze": [{"kanal": "mid", "satz": "dein GTA-6-Tag-1-Stream ist mir aufgefallen."}]}])
    _, rows, messages = outreach.export(conn, cfg, NOW, llm=LLM(conn, cfg, fc))
    msg = messages[rows[0]["id"]]
    assert msg.startswith("Hi Mid, dein GTA-6-Tag-1-Stream ist mir aufgefallen.\nIch baue") and "Editor" not in msg
    assert fc.calls[0]["model"] == "claude-haiku-5-5"


def test_outreach_next_run_is_10_local(cfg):
    nxt = outreach.next_run(cfg, datetime(2026, 11, 19, 12, tzinfo=UTC))  # 13 Uhr Berlin
    assert nxt.hour == 10 and nxt.day == 20
