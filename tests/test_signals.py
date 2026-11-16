"""M5: Auf einem 30-Minuten-Testverlauf mit drei markierten Momenten landen mindestens zwei unter den Top 5."""

import random
from datetime import UTC, datetime, timedelta

import pytest

from clips.core import tools
from clips.ingest.media import stamp
from clips.signals import audio, fuse, viewer_clips
from clips.signals.chat import ChatCounter, PRIVMSG, is_hype

START = int(datetime(2026, 11, 19, 10, 0, tzinfo=UTC).timestamp())
MOMENTS = (600, 1200, 1700)


def _stream(conn):
    sid = conn.execute("INSERT INTO streamers (display_name, platform, login, status) VALUES ('B','twitch','b','watch')").lastrowid
    return conn.execute(
        "INSERT INTO streams (streamer_id, platform, platform_stream_id, started_at) VALUES (?,?,?,?)",
        (sid, "twitch", "s1", datetime.fromtimestamp(START, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")),
    ).lastrowid


def _synthetic(conn, cfg, stream_id, with_audio=True, with_chat=True):
    rnd = random.Random(7)
    rows = []
    for s in range(1800):
        a = -30 + rnd.gauss(0, 2.5)
        chat = rnd.choice([0, 1, 1, 2])
        hype = 1 if rnd.random() < 0.1 else 0
        for m in MOMENTS:
            if m <= s < m + 4:
                a = -9 + rnd.gauss(0, 1)
            lag = cfg.signals.chat_lag_s
            if m != 1700 and m + lag <= s < m + lag + 8:  # dritter Moment nur im Audio
                chat, hype = 9, 8
        rows.append((stream_id, START + s, chat if with_chat else None, hype if with_chat else None,
                     a if with_audio else None))
    conn.executemany("INSERT INTO signal_seconds (stream_id, t, chat, chat_hype, audio) VALUES (?,?,?,?,?)", rows)


def _hits(peaks):
    return sum(any(abs(p.t - (START + m)) <= 10 for p in peaks[:5]) for m in MOMENTS)


def test_three_marked_moments_found(conn, cfg):
    sid = _stream(conn)
    _synthetic(conn, cfg, sid)
    peaks = fuse.detect_range(conn, cfg, sid, START + 180, START + 1800)
    assert _hits(peaks) >= 2


def test_works_without_audio_and_without_chat(conn, cfg):
    sid = _stream(conn)
    _synthetic(conn, cfg, sid, with_audio=False)
    assert _hits(fuse.detect_range(conn, cfg, sid, START + 180, START + 1800)) >= 2  # nur Chat (offizieller Weg)
    sid2 = conn.execute("INSERT INTO streams (streamer_id, platform, platform_stream_id, started_at) "
                        "VALUES (1,'kick','k1','2026-11-19T10:00:00Z')").lastrowid
    _synthetic(conn, cfg, sid2, with_chat=False)
    assert _hits(fuse.detect_range(conn, cfg, sid2, START + 180, START + 1800)) >= 2  # nur Audio (Kick)


def test_viewer_clips_alone_point_to_moment(conn, cfg):
    sid = _stream(conn)
    for i, m in enumerate(MOMENTS):
        conn.execute("INSERT INTO viewer_clips (clip_id, stream_id, moment_t, views) VALUES (?,?,?,?)",
                     (f"c{i}", sid, START + m + 2, 50))
    conn.executemany("INSERT INTO signal_seconds (stream_id, t, chat, chat_hype) VALUES (?,?,1,0)",
                     [(sid, START + s) for s in range(1800)])
    peaks = fuse.detect_range(conn, cfg, sid, START + 180, START + 1800)
    assert _hits(peaks) == 3


def test_create_candidates_once_with_window(conn, cfg):
    sid = _stream(conn)
    _synthetic(conn, cfg, sid)
    stream = conn.execute("SELECT * FROM streams WHERE id = ?", (sid,)).fetchone()
    now = datetime.fromtimestamp(START + 1260 + cfg.signals.detect_delay_s, UTC)
    ids = fuse.create_candidates(conn, cfg, stream, now)
    assert ids
    c = conn.execute("SELECT * FROM candidates WHERE id = ?", (ids[0],)).fetchone()
    assert c["t_end"] - c["t_start"] == 45 and c["status"] == "new"
    assert fuse.create_candidates(conn, cfg, stream, now) == []  # keine Dubletten


def test_zscores_need_history():
    assert fuse.zscores([1.0] * 10 + [50.0], 1200, 180)[-1] == 0.0
    z = fuse.zscores([1.0, 2.0] * 100 + [50.0], 1200, 180)
    assert z[-1] > 5


def test_chat_parsing_and_hype():
    m = PRIVMSG.match("@badge-info=;color= :user!user@user.tmi.twitch.tv PRIVMSG #papaplatte :KEKW was war das")
    assert m and m.group(1) == "papaplatte" and is_hype(m.group(2))
    assert not is_hype("guten abend zusammen") and is_hype("ALTER WAS") and is_hype("digga")


def test_chat_counter_flush(conn):
    c = ChatCounter()
    for text in ("hi", "LUL", "LUL"):
        c.add(5, text, 1000.2)
    c.add(5, "x", 1001)
    c.flush(conn)
    c.add(5, "W", 1000.9)
    c.flush(conn)
    r = conn.execute("SELECT chat, chat_hype FROM signal_seconds WHERE stream_id = 5 AND t = 1000").fetchone()
    assert (r["chat"], r["chat_hype"]) == (4, 3)


def test_viewer_clip_moment_estimate():
    vod = datetime(2026, 11, 19, 10, 0, tzinfo=UTC)
    assert viewer_clips.moment_time({"duration": 30, "vod_offset": 100, "created_at": "x"}, vod) == vod.timestamp() + 118
    t = viewer_clips.moment_time({"duration": 30, "vod_offset": None, "created_at": "2026-11-19T10:10:00Z"}, None)
    assert t == vod.timestamp() + 600 - 12 - 5


def test_audio_loudness_from_segments(conn, cfg, tmp_path):
    try:
        ff = tools.ffmpeg(cfg)
    except tools.ToolError:
        pytest.skip("ffmpeg fehlt")
    buf = tmp_path / "buf"
    buf.mkdir()
    t0 = datetime(2026, 11, 19, 10, 0, tzinfo=UTC)
    # 6 s leiser Ton, Sekunde 3–4 laut
    tools.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
               "sine=frequency=440:duration=6,volume='if(between(t,3,4),1.0,0.03)':eval=frame",
               "-c:a", "aac", str(buf / f"{stamp(t0)}.mp4")])
    sid = _stream(conn)
    assert audio.process_new_segments(conn, cfg, sid, buf, include_last=True) == 1
    vals = {r["t"] - int(t0.timestamp()): r["audio"] for r in conn.execute("SELECT t, audio FROM signal_seconds")}
    assert vals[3] > vals[1] + 15
    assert audio.process_new_segments(conn, cfg, sid, buf, include_last=True) == 0
