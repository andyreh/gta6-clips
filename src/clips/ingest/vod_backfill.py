"""GTA-6-Streams aus der Vergangenheit nachholen (Andy, 19.11.): Twitch-VODs der Kampagnen-Streamer.

Signal sind die Zuschauer-Clips (offizielle Helix-API, mit Kategorie und VOD-Position): Jeder GTA-6-Clip wird ein
Kandidat. Geladen wird nur das Fenster um den Moment (streamlink mit Startversatz), nie das ganze VOD. Rechte prüft
wie immer die Redaktion je Moment (Footage-Fenster der Erlaubnis, Release-Regel).
Fehlt Material im Puffer (z. B. nach einem Neustart), holt `fetch_window` den Moment ebenfalls aus dem VOD.
"""

from __future__ import annotations

import asyncio
import re
import sqlite3
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import httpx

from clips.core import jobs, tools
from clips.core.audit import audit
from clips.core.config import ROOT, Config, secret
from clips.core.db import iso, parse_iso, utcnow
from clips.discovery.twitch import TwitchClient
from clips.ingest.inbox import add_candidate
from clips.ingest.media import MediaMissing

JOB = "vod.backfill"
EVERY_H = 3
MAX_AGE_D = 14
PER_VOD_H = 1.5  # stärkste Zuschauer-Clips je Stream-Stunde → Kandidaten (mind. 6, max. 25 je VOD)
MIN_CLIP_VIEWS = 2
STREAMLINK = ROOT / ".venv" / "bin" / "streamlink"


def parse_duration(text: str) -> int:
    """Twitch-Dauer „3h2m10s“ → Sekunden."""
    return sum(int(n) * {"h": 3600, "m": 60, "s": 1}[u] for n, u in re.findall(r"(\d+)([hms])", text or ""))


def playable(vod_id: str) -> bool:
    """Öffentlich abspielbar? Abonnenten-VODs liefern keine Streams."""
    r = subprocess.run([str(STREAMLINK), f"https://www.twitch.tv/videos/{vod_id}"], capture_output=True, text=True,
                       timeout=60)
    return "Available streams" in r.stdout


def campaign_streamers(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Twitch-Streamer mit bestätigter Erlaubnis (Mitschnitt erlaubt): aktive Kampagnen und schriftliche Zusagen."""
    return conn.execute(
        "SELECT DISTINCT s.id, s.login, s.platform_user_id, s.language, p.id AS permission_id, p.footage_from "
        "FROM permissions p LEFT JOIN campaigns c ON c.id = p.campaign_id JOIN streamers s ON s.id = p.streamer_id "
        "WHERE ((p.kind = 'campaign' AND c.status = 'active') OR p.kind = 'direct_written') "
        "AND p.revoked_at IS NULL AND p.confirmed_by_owner_at IS NOT NULL "
        "AND s.platform = 'twitch' AND p.ingest_modes LIKE '%recorder%' "
        "AND s.platform_user_id IS NOT NULL").fetchall()


def _stream_row(conn: sqlite3.Connection, s: sqlite3.Row, v: dict, start: datetime, end: datetime) -> int | None:
    """Stream-Zeile zum VOD finden oder anlegen; None, solange der Stream noch läuft."""
    row = conn.execute("SELECT id, ended_at FROM streams WHERE platform = 'twitch' AND platform_stream_id = ?",
                       (v.get("stream_id"),)).fetchone() if v.get("stream_id") else None
    if row:
        return row["id"] if row["ended_at"] else None
    return conn.execute(
        "INSERT INTO streams (streamer_id, platform_stream_id, title, game, started_at, ended_at, platform, language, "
        "eligible_permission_id, ingest_mode, last_seen_at) VALUES (?,?,?,?,?,?,'twitch',?,?,'recorder',?)",
        (s["id"], v.get("stream_id") or f"vod:{v['id']}", v.get("title"), "Grand Theft Auto VI", iso(start), iso(end),
         s["language"], s["permission_id"], iso(end))).lastrowid


def run(conn: sqlite3.Connection, cfg: Config, twitch: TwitchClient) -> list[str]:
    if not cfg.ingest.allow_recorder:
        return []
    gta = twitch.game_id(cfg.discovery.twitch_game)
    floor = max(cfg.release_at, utcnow() - timedelta(days=MAX_AGE_D))
    messages = []
    for s in campaign_streamers(conn):
        videos = twitch.get("/videos", [("user_id", s["platform_user_id"]), ("type", "archive"), ("first", "20")])
        for v in videos.get("data") or []:
            if conn.execute("SELECT 1 FROM vod_backfill WHERE video_id = ?", (v["id"],)).fetchone():
                continue
            start = parse_iso(v["created_at"])
            end = start + timedelta(seconds=parse_duration(v.get("duration", "")))
            since = max(floor, parse_iso(s["footage_from"]) if s["footage_from"] else floor)
            if end < since:
                continue
            clips = twitch.get("/clips", [("broadcaster_id", s["platform_user_id"]), ("first", "100"),
                                          ("started_at", iso(start)), ("ended_at", iso(end + timedelta(hours=1)))])
            moments = sorted((c for c in clips.get("data") or [] if c.get("video_id") == v["id"]
                              and c.get("vod_offset") is not None and c.get("game_id") == gta
                              and c.get("view_count", 0) >= MIN_CLIP_VIEWS), key=lambda c: -c["view_count"])
            sid = _stream_row(conn, s, v, start, end)
            if sid is None:
                continue  # läuft noch live → später
            made = []
            if not playable(v["id"]):
                moments = []
                messages.append(f"🚧 VOD von {s['login']} ({start:%d.%m.}) ist nur für Abonnenten – nicht nachholbar.")
            limit = min(25, max(6, round((end - start).total_seconds() / 3600 * PER_VOD_H)))
            for c in moments[:limit]:
                peak = int(start.timestamp()) + int(c["vod_offset"]) + int(c.get("duration", 30) * 0.6)
                if peak < since.timestamp():
                    continue
                cid = add_candidate(conn, cfg, sid, int(start.timestamp()), peak, float(c["view_count"]),
                                    {"zuschauer_clip": c.get("title"), "clip_views": c["view_count"], "quelle": "VOD"})
                if cid:
                    made.append(cid)
            conn.execute("INSERT INTO vod_backfill (video_id, stream_id, streamer_id, created_at, duration_s, "
                         "candidates, processed_at) VALUES (?,?,?,?,?,?,?)",
                         (v["id"], sid, s["id"], v["created_at"], int((end - start).total_seconds()), len(made),
                          iso(utcnow())))
            audit(conn, "ingest", "vod.backfill", f"twitch:{v['id']}", "ok", details={"candidates": len(made)})
            if made:
                messages.append(f"⏪ VOD von {s['login']} ({start:%d.%m. %H:%M} UTC) nachgeholt: {len(made)} GTA-6-Momente "
                                "aus Zuschauer-Clips gehen an die Redaktion.")
    return messages


def vod_for(conn: sqlite3.Connection, cfg: Config, stream: sqlite3.Row, http: httpx.Client | None) -> tuple[str, datetime] | None:
    """VOD-ID und Startzeit zu einem (vergangenen oder laufenden) Twitch-Stream."""
    row = conn.execute("SELECT video_id, created_at FROM vod_backfill WHERE stream_id = ?", (stream["id"],)).fetchone()
    if row:
        return row["video_id"], parse_iso(row["created_at"])
    uid = conn.execute("SELECT platform_user_id FROM streamers WHERE id = ?", (stream["streamer_id"],)).fetchone()[0]
    if not (uid and secret("TWITCH_CLIENT_ID")):
        return None
    tw = TwitchClient(secret("TWITCH_CLIENT_ID"), secret("TWITCH_CLIENT_SECRET"), http or httpx.Client(timeout=30))
    started = parse_iso(stream["started_at"])
    for v in tw.get("/videos", [("user_id", uid), ("type", "archive"), ("first", "20")]).get("data") or []:
        if v.get("stream_id") == stream["platform_stream_id"] or abs((parse_iso(v["created_at"]) - started).total_seconds()) < 900:
            return v["id"], parse_iso(v["created_at"])
    return None


def fetch_window(conn: sqlite3.Connection, cfg: Config, stream: sqlite3.Row, start: datetime, end: datetime, out: Path,
                 http: httpx.Client | None = None) -> Path:
    """[start, end] aus dem Twitch-VOD laden (nur dieses Fenster) und wie der Puffer-Schnitt als MP4 ablegen."""
    if stream["platform"] != "twitch" or not cfg.ingest.allow_recorder:
        raise MediaMissing("kein VOD-Weg für diese Quelle")
    vod = vod_for(conn, cfg, stream, http)
    if vod is None:
        raise MediaMissing("kein Twitch-VOD gefunden")
    vod_id, created = vod
    offset = max(0.0, (start - created).total_seconds())
    raw = out.with_suffix(".vod.ts")
    subprocess.run([str(STREAMLINK), "-f", "-o", str(raw), "--hls-start-offset", f"{offset:.0f}s",
                    "--stream-segmented-duration", f"{(end - start).total_seconds() + 2:.0f}s",
                    f"https://www.twitch.tv/videos/{vod_id}", cfg.tools.streamlink_quality],
                   stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, timeout=600)
    if not raw.exists() or raw.stat().st_size < 100_000:
        raw.unlink(missing_ok=True)
        raise MediaMissing(f"VOD {vod_id} lieferte kein Material")
    try:
        tools.run([tools.ffmpeg(cfg), "-hide_banner", "-loglevel", "error", "-y", "-i", str(raw),
                   "-t", f"{(end - start).total_seconds():.3f}", "-map", "0:v:0", "-map", "0:a:0?",
                   "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                   "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], timeout=300)
    finally:
        raw.unlink(missing_ok=True)
    return out


def make_handlers(conn: sqlite3.Connection, cfg: Config, notify, twitch: TwitchClient | None) -> dict[str, jobs.Handler]:
    async def handler(payload: dict) -> None:
        jobs.ensure_scheduled(conn, JOB, utcnow() + timedelta(hours=EVERY_H))
        if twitch is None:
            return
        for msg in await asyncio.to_thread(run, conn, cfg, twitch):
            await notify(msg, [])

    return {JOB: handler}


def schedule(conn: sqlite3.Connection) -> None:
    jobs.ensure_scheduled(conn, JOB, utcnow() + timedelta(minutes=2))
