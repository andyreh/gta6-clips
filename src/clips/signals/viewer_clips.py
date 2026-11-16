"""Von Zuschauern erstellte Twitch-Clips als Signal (nur Metadaten, offiziell über Get Clips)."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

from clips.core.db import iso, utcnow
from clips.discovery.twitch import TwitchClient


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def moment_time(clip: dict, vod_created: datetime | None) -> float:
    """Geschätzter Zeitpunkt des Moments (Unix-Sekunden, Sendezeit)."""
    dur = float(clip.get("duration") or 30)
    if vod_created is not None and clip.get("vod_offset") is not None:
        return vod_created.timestamp() + float(clip["vod_offset"]) + dur * 0.6
    # Clip endet etwa beim Klick; Zuschauer sehen den Stream ein paar Sekunden verzögert
    return _ts(clip["created_at"]).timestamp() - dur * 0.4 - 5


def poll(conn: sqlite3.Connection, tw: TwitchClient, stream: sqlite3.Row, broadcaster_id: str,
         lookback: timedelta = timedelta(minutes=30), vod_cache: dict[str, datetime] | None = None) -> int:
    vod_cache = vod_cache if vod_cache is not None else {}
    since = max(_ts(stream["started_at"]), utcnow() - lookback)
    body = tw.get("/clips", [("broadcaster_id", broadcaster_id), ("started_at", iso(since)), ("first", "100")])
    n = 0
    for c in body.get("data") or []:
        vid = c.get("video_id") or ""
        if vid and vid not in vod_cache:
            vids = tw.get("/videos", [("id", vid)]).get("data") or []
            if vids:
                vod_cache[vid] = _ts(vids[0]["created_at"])
        conn.execute(
            "INSERT INTO viewer_clips (clip_id, stream_id, moment_t, views, created_at, last_checked_at) "
            "VALUES (?,?,?,?,?,?) ON CONFLICT(clip_id) DO UPDATE SET views = excluded.views, "
            "last_checked_at = excluded.last_checked_at",
            (c["id"], stream["id"], moment_time(c, vod_cache.get(vid)), int(c.get("view_count") or 0),
             c["created_at"], iso(utcnow())),
        )
        n += 1
    return n
