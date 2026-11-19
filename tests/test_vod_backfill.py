from clips.ingest import vod_backfill as vb
from clips.rights import registry


class FakeTwitch:
    def __init__(self, videos, clips):
        self.videos, self.clip_list = videos, clips

    def game_id(self, name):
        return "gta6"

    def get(self, path, params):
        return {"data": self.videos if path == "/videos" else self.clip_list}


def _setup(conn, campaign_status="active"):
    sid = registry.add_streamer(conn, "twitch", "lacy", "Lacy", language="en")
    conn.execute("UPDATE streamers SET platform_user_id = '42' WHERE id = ?", (sid,))
    conn.execute("INSERT INTO campaigns (id, source, external_id, title, url, status) VALUES (9, 'x', '9', 't', 'u', ?)",
                 (campaign_status,))
    pid = registry.add_permission(conn, sid, "campaign", ["tiktok"], ["en"], ["recorder"], evidence_url="u", campaign_id=9)
    conn.execute("UPDATE permissions SET confirmed_by_owner_at = '2026-11-18T00:00:00Z' WHERE id = ?", (pid,))
    return sid


import pytest


@pytest.fixture(autouse=True)
def _playable(monkeypatch):
    monkeypatch.setattr(vb, "playable", lambda vod_id: True)


def _cfg(cfg):
    return cfg.model_copy(update={"ingest": cfg.ingest.model_copy(update={"allow_recorder": True})})


def test_parse_duration():
    assert vb.parse_duration("3h2m10s") == 3 * 3600 + 130
    assert vb.parse_duration("45s") == 45


def test_backfill_creates_candidates_from_gta_viewer_clips(conn, cfg):
    _setup(conn)
    video = {"id": "v1", "stream_id": "s1", "created_at": "2026-11-19T00:00:00Z", "duration": "2h0m0s", "title": "GTA 6"}
    clips = [
        {"video_id": "v1", "vod_offset": 600, "game_id": "gta6", "view_count": 50, "duration": 30, "title": "a"},
        {"video_id": "v1", "vod_offset": 3000, "game_id": "gta6", "view_count": 9, "duration": 30, "title": "b"},
        {"video_id": "v1", "vod_offset": 4000, "game_id": "other", "view_count": 99, "duration": 30, "title": "c"},
        {"video_id": "v2", "vod_offset": 100, "game_id": "gta6", "view_count": 99, "duration": 30, "title": "d"},
    ]
    msgs = vb.run(conn, _cfg(cfg), FakeTwitch([video], clips))
    assert len(msgs) == 1
    assert conn.execute("SELECT COUNT(*) FROM candidates").fetchone()[0] == 2  # nur GTA-Clips dieses VODs
    assert conn.execute("SELECT candidates FROM vod_backfill WHERE video_id = 'v1'").fetchone()[0] == 2
    assert vb.run(conn, _cfg(cfg), FakeTwitch([video], clips)) == []  # schon erledigt


def test_backfill_skips_inactive_and_pre_release(conn, cfg):
    _setup(conn, "joined")
    video = {"id": "v1", "stream_id": "s1", "created_at": "2026-11-19T00:00:00Z", "duration": "1h0m0s"}
    clip = [{"video_id": "v1", "vod_offset": 60, "game_id": "gta6", "view_count": 5, "duration": 30}]
    assert vb.run(conn, _cfg(cfg), FakeTwitch([video], clip)) == []  # Kampagne nicht aktiv
    conn.execute("UPDATE campaigns SET status = 'active'")
    old = {**video, "id": "v0", "created_at": "2026-11-10T00:00:00Z"}
    assert vb.run(conn, _cfg(cfg), FakeTwitch([old], clip)) == []  # vor dem Release
    off = cfg.model_copy(update={"ingest": cfg.ingest.model_copy(update={"allow_recorder": False})})
    assert vb.run(conn, off, FakeTwitch([video], clip)) == []  # ohne Mitschnitt-Freigabe nichts
