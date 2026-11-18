import asyncio
import shlex
from datetime import UTC, datetime, timedelta

import pytest

from clips.core import flags, tools
from clips.discovery.run import Fetched, process
from clips.ingest import local_file, media, storage
from clips.ingest.recorder import Recorder, may_record
from clips.rights import registry

from test_discovery import Inbox, ls

T0 = datetime(2026, 11, 19, 10, 0, 0, tzinfo=UTC)


@pytest.fixture
def ff(cfg):
    try:
        return tools.ffmpeg(cfg)
    except tools.ToolError:
        pytest.skip("ffmpeg fehlt")


def make_clip(ff, path, seconds, freq=440):
    tools.run([ff, "-hide_banner", "-loglevel", "error", "-y",
               "-f", "lavfi", "-i", f"testsrc2=size=320x180:rate=30:duration={seconds}",
               "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={seconds}",
               "-c:v", "libx264", "-preset", "ultrafast", "-g", "30", "-c:a", "aac", "-shortest", str(path)])
    return path


# ---------------------------------------------------------------- Puffer und Ausschneiden


def test_extract_across_segments(cfg, ff, tmp_path):
    buf = tmp_path / "buf"
    buf.mkdir()
    for i in range(3):  # drei 4-s-Segmente ab T0
        make_clip(ff, buf / f"{media.stamp(T0 + timedelta(seconds=4 * i))}.ts", 4, 300 + 100 * i)
    cfg = cfg.model_copy(update={"tools": cfg.tools.model_copy(update={"segment_s": 4})})
    segs = media.segments(cfg, buf)
    assert len(segs) == 3 and abs((segs[-1].end - T0).total_seconds() - 12) < 0.1
    out = media.extract(cfg, buf, T0 + timedelta(seconds=3), T0 + timedelta(seconds=9), tmp_path / "cut.mp4")
    assert abs(tools.duration(cfg, out) - 6.0) < 0.2
    wav = media.extract_audio(cfg, buf, T0 + timedelta(seconds=1), T0 + timedelta(seconds=2), tmp_path / "a.wav")
    assert abs(tools.duration(cfg, wav) - 1.0) < 0.05
    with pytest.raises(media.MediaMissing):
        media.extract(cfg, buf, T0 + timedelta(seconds=10), T0 + timedelta(seconds=20), tmp_path / "x.mp4")


def test_gap_detected(cfg, ff, tmp_path):
    buf = tmp_path / "buf"
    buf.mkdir()
    make_clip(ff, buf / f"{media.stamp(T0)}.ts", 2)
    make_clip(ff, buf / f"{media.stamp(T0 + timedelta(seconds=120))}.ts", 2)
    with pytest.raises(media.MediaMissing):
        media.extract(cfg, buf, T0 + timedelta(seconds=1), T0 + timedelta(seconds=121), tmp_path / "x.mp4")


def test_local_file_register(conn, cfg, ff, tmp_path):
    sid = registry.add_streamer(conn, "twitch", "bob", status="watch")
    src = make_clip(ff, tmp_path / "campaign.mp4", 5)
    stream_id = local_file.register(conn, cfg, sid, src, T0)
    row = conn.execute("SELECT * FROM streams WHERE id = ?", (stream_id,)).fetchone()
    assert row["ingest_mode"] == "local_file" and row["ended_at"] == "2026-11-19T10:00:05Z"
    out = media.extract(cfg, cfg.data_path / "buffer" / row["buffer_dir"].split("/")[-1],
                        T0 + timedelta(seconds=1), T0 + timedelta(seconds=3), tmp_path / "c.mp4")
    assert out.exists()
    assert local_file.register(conn, cfg, sid, src, T0) == stream_id  # idempotent


# ---------------------------------------------------------------- Plattenwächter


def test_storage_prunes_and_pauses(conn, cfg, tmp_path):
    d = cfg.data_path / "buffer" / "twitch-bob-1"
    d.mkdir(parents=True)
    now = T0 + timedelta(hours=5)
    old = d / f"{media.stamp(T0)}.ts"
    recent = d / f"{media.stamp(now - timedelta(minutes=1))}.ts"
    mid = d / f"{media.stamp(now - timedelta(hours=1))}.ts"
    for p in (old, recent, mid):
        p.write_bytes(b"x")
    assert storage.enforce(conn, cfg, now, free=lambda: 50) == "ok"
    assert not old.exists() and mid.exists()  # Ringpuffer 2 h
    assert storage.enforce(conn, cfg, now, free=lambda: 10) == "pruned"
    assert not mid.exists() and recent.exists()  # jüngste Minuten bleiben
    assert storage.enforce(conn, cfg, now, free=lambda: 5) == "paused"
    assert flags.is_set(conn, storage.INGEST_PAUSE)
    storage.enforce(conn, cfg, now, free=lambda: 50)
    assert not flags.is_set(conn, storage.INGEST_PAUSE)


# ---------------------------------------------------------------- Mitschnitt


NOW = datetime.now(UTC)


async def _campaign_stream(conn, cfg, login="paid", modes=("recorder",)):
    sid = registry.add_streamer(conn, "twitch", login, status="watch")
    cid = conn.execute("INSERT INTO campaigns (source, external_id, title, status) VALUES ('x',?,'t','joined')",
                       (login,)).lastrowid
    pid = registry.add_permission(conn, sid, "campaign", ["tiktok"], ["en"], list(modes), evidence_url="x",
                                  campaign_id=cid, valid_from=NOW - timedelta(days=1))
    registry.confirm(conn, pid)
    s = ls(login, lang="en").model_copy(update={"started_at": NOW - timedelta(minutes=5)})
    await process(conn, cfg, Fetched(register={"twitch": [s]}), Inbox(), NOW)
    return sid, pid


def fake_command(ff):
    def build(row, out_dir):
        return shlex.join([ff, "-hide_banner", "-loglevel", "error", "-re", "-f", "lavfi", "-i",
                           "testsrc2=size=160x90:rate=10", "-c:v", "libx264", "-preset", "ultrafast", "-g", "10",
                           "-f", "segment", "-segment_time", "1", "-strftime", "1",
                           str(out_dir / "%Y%m%dT%H%M%SZ.ts")])
    return build


async def test_recorder_starts_writes_and_stops_on_revoke(conn, cfg, ff):
    sid, pid = await _campaign_stream(conn, cfg)
    inbox = Inbox()
    rec = Recorder(cfg, inbox, fake_command(ff))
    try:
        stats = await rec.sync(conn)
        assert stats["started"] == 1 and "Mitschnitt läuft" in inbox.messages[0]
        await asyncio.sleep(2.5)
        run = next(iter(rec.running.values()))
        assert len(list(run.out_dir.glob("*.ts"))) >= 1
        registry.revoke(conn, pid, "Test")
        stats = await rec.sync(conn)
        assert stats["stopped"] == 1 and rec.running == {}
    finally:
        await rec.stop_all(conn)


async def test_recorder_respects_switch_and_mode(conn, cfg, ff):
    await _campaign_stream(conn, cfg)
    off = cfg.model_copy(update={"ingest": cfg.ingest.model_copy(update={"allow_recorder": False})})
    rec = Recorder(off, Inbox(), fake_command(ff))
    assert (await rec.sync(conn))["started"] == 0
    flags.set_flag(conn, storage.INGEST_PAUSE, True, "test")
    rec = Recorder(cfg, Inbox(), fake_command(ff))
    assert (await rec.sync(conn))["started"] == 0


async def test_direct_consent_recorded_with_reserved_slot(conn, cfg, ff):
    cfg = cfg.model_copy(update={"ingest": cfg.ingest.model_copy(update={"max_parallel": 1})})
    await _campaign_stream(conn, cfg, login="paid")  # Kampagne mit höherer Priorität
    sid = registry.add_streamer(conn, "twitch", "direct", status="watch")
    pid = registry.add_permission(conn, sid, "direct_written", ["tiktok"], ["de"], ["official", "recorder"],
                                  evidence_url="x", valid_from=NOW - timedelta(days=1))
    registry.confirm(conn, pid)
    await process(conn, cfg, Fetched(register={"twitch": [ls("paid", lang="en").model_copy(update={"started_at": NOW}),
                                                          ls("direct", viewers=50).model_copy(update={"started_at": NOW})]}),
                  Inbox(), NOW)
    row = conn.execute("SELECT st.*, s.login FROM streams st JOIN streamers s ON s.id = st.streamer_id "
                       "WHERE s.login = 'direct'").fetchone()
    assert row["ingest_mode"] == "recorder" and may_record(conn, cfg, row)
    rec = Recorder(cfg, Inbox(), fake_command(ff))
    try:
        await rec.sync(conn)
        logins = {conn.execute("SELECT s.login FROM streams st JOIN streamers s ON s.id = st.streamer_id WHERE st.id = ?",
                               (k,)).fetchone()[0] for k in rec.running}
        assert logins == {"direct"}  # einziger Platz geht an die direkte Zusage
    finally:
        await rec.stop_all(conn)


def test_youtube_watch_targets_active_campaigns_only(conn, cfg):
    from clips.ingest import youtube_watch as yw
    from clips.rights import registry

    sid = registry.add_streamer(conn, "youtube", "tomovids", "Tomo", language="en")
    for cid, status in ((501, "active"), (502, "joined")):
        conn.execute("INSERT INTO campaigns (id, source, external_id, title, url, status) VALUES (?, 'x', ?, 't', 'u', ?)",
                     (cid, str(cid), status))
        pid = registry.add_permission(conn, sid, "campaign", ["tiktok"], ["en"], ["local_file"], evidence_url="u",
                                      campaign_id=cid)
        conn.execute("UPDATE permissions SET confirmed_by_owner_at = '2026-11-18T00:00:00Z' WHERE id = ?", (pid,))
    on = cfg.model_copy(update={"ingest": cfg.ingest.model_copy(update={"youtube_all_campaigns": True,
                                                                        "youtube_campaign_exceptions": []})})
    off = cfg.model_copy(update={"ingest": cfg.ingest.model_copy(update={"youtube_all_campaigns": False,
                                                                         "youtube_campaign_exceptions": []})})
    assert yw.targets(conn, on) == [(501, "tomovids")]  # nur aktive Kampagne
    assert yw.targets(conn, off) == []                    # ohne Freigabe nichts
