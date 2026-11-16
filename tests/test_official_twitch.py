from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import httpx
import pytest

from clips.ingest import official_twitch as ot
from clips.ingest import tokens

START = datetime(2026, 11, 19, 8, 0, tzinfo=UTC)


def test_tokens_roundtrip_encrypted(cfg):
    tokens.save(cfg, "x", {"access_token": "geheim"})
    raw = (cfg.data_path / "tokens" / "x.bin").read_bytes()
    assert b"geheim" not in raw and tokens.load(cfg, "x") == {"access_token": "geheim"}
    assert tokens.load(cfg, "fehlt") is None


def test_authorize_url_has_scopes_and_state():
    url = ot.authorize_url("cid", "st8")
    q = parse_qs(url.split("?", 1)[1])
    assert q["scope"] == ["clips:edit editor:manage:clips channel:manage:clips"]
    assert q["redirect_uri"] == [ot.REDIRECT] and q["state"] == ["st8"]


def make_client(cfg, handler):
    tokens.save(cfg, ot.TOKEN_REF, {"access_token": "old", "refresh_token": "r", "user_id": "andy1", "login": "andy"})
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return ot.EditorClient(cfg, http, "cid", "sec")


def test_fetch_moment_from_vod_downloads_both_formats(cfg, tmp_path):
    seen = {}

    def handler(req: httpx.Request):
        p, q = req.url.path, parse_qs(req.url.query.decode())
        if req.url.host == "id.twitch.tv":
            return httpx.Response(200, json={"access_token": "new", "refresh_token": "r2"})
        if req.headers.get("Authorization") == "Bearer old":
            return httpx.Response(401, json={"message": "Invalid OAuth token"})
        if p == "/helix/videos":
            return httpx.Response(200, json={"data": [{"id": "v1", "created_at": "2026-11-19T08:00:30Z"}]})
        if p == "/helix/videos/clips":
            seen.update(q)
            return httpx.Response(202, json={"data": [{"id": "clipA", "edit_url": "x"}]})
        if p == "/helix/clips" and req.method == "GET":
            return httpx.Response(200, json={"data": [{"id": "clipA"}]})
        if p == "/helix/clips/downloads":
            assert q["editor_id"] == ["andy1"]
            return httpx.Response(200, json={"data": [{"clip_id": "clipA",
                                  "landscape_download_url": "https://dl/l.mp4", "portrait_download_url": "https://dl/p.mp4"}]})
        if req.url.host == "dl":
            return httpx.Response(200, content=b"video-" + p.encode())
        return httpx.Response(404)

    c = make_client(cfg, handler)
    out = c.fetch_moment("b1", START, START + timedelta(minutes=10), START + timedelta(minutes=10, seconds=40),
                         tmp_path, "Test")
    assert out["landscape"].read_bytes() == b"video-/l.mp4" and out["portrait"].exists()
    # vod_offset = Ende relativ zum VOD-Start (08:00:30) → 10:40 - 0:30 = 610 s
    assert seen["vod_offset"] == ["610"] and seen["duration"] == ["40.0"] and seen["editor_id"] == ["andy1"]
    assert tokens.load(cfg, ot.TOKEN_REF)["access_token"] == "new"  # erneuert nach 401


def test_not_editor_raises(cfg, tmp_path):
    def handler(req):
        if req.url.path == "/helix/videos":
            return httpx.Response(200, json={"data": [{"id": "v1", "created_at": "2026-11-19T08:00:00Z"}]})
        return httpx.Response(403, json={"message": "forbidden"})

    c = make_client(cfg, handler)
    with pytest.raises(ot.NotEditor):
        c.fetch_moment("b1", START, START + timedelta(minutes=1), START + timedelta(minutes=1, seconds=30), tmp_path, "t")


def test_is_editor(cfg):
    def handler(req):
        if req.url.path == "/helix/clips":
            return httpx.Response(200, json={"data": [{"id": "c9"}]})
        return httpx.Response(403)

    assert make_client(cfg, handler).is_editor("b1") is False


def test_missing_token_tells_how_to_connect(cfg):
    with pytest.raises(ot.ApiError, match="clips twitch connect"):
        ot.EditorClient(cfg, httpx.Client(), "cid", "sec")
