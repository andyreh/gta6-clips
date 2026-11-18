"""Startet die YouTube-Livestream-Aufnahme (scripts/youtube_live.py) von selbst, sobald ein Streamer einer Kampagne mit
YouTube-Ausnahme live geht (Andy, 18.11.: „solange ich Clips machen darf, will ich sie auch posten“; Tomo streamt auf
YouTube und wurde bisher nur nach manuellem Start aufgenommen). Prüft alle 5 Minuten die öffentliche Seite
youtube.com/@<kanal>/live (kein API-Schlüssel nötig). Aktive Kampagnen in `ingest.youtube_campaign_exceptions` bzw. mit
`ingest.youtube_all_campaigns` alle aktiven Kampagnen (Andy, 18.11. abends); das Skript prüft vor jedem Stück erneut.
"""

from __future__ import annotations

import logging
import re
import sqlite3
import subprocess
import sys
from datetime import timedelta

import httpx

from clips.core import jobs
from clips.core.config import ROOT, Config
from clips.core.db import utcnow

log = logging.getLogger(__name__)
JOB = "ingest.youtube_watch"
EVERY = timedelta(minutes=5)


def live_video(http: httpx.Client, channel: str) -> str | None:
    """Video-ID des laufenden Livestreams oder None."""
    r = http.get(f"https://www.youtube.com/@{channel}/live", follow_redirects=True,
                 headers={"Accept-Language": "en"}, timeout=20)
    if r.status_code != 200 or '"isLive":true' not in r.text:
        return None
    m = re.search(r'<link rel="canonical" href="https://www\.youtube\.com/watch\?v=([\w-]{11})"', r.text)
    return m.group(1) if m else None


def targets(conn: sqlite3.Connection, cfg: Config) -> list[tuple[int, str]]:
    rows = conn.execute(
        "SELECT c.id, s.login FROM campaigns c JOIN permissions p ON p.campaign_id = c.id AND p.revoked_at IS NULL "
        "AND p.confirmed_by_owner_at IS NOT NULL AND p.kind = 'campaign' JOIN streamers s ON s.id = p.streamer_id "
        "WHERE c.status = 'active' AND s.platform = 'youtube'").fetchall()
    allowed = set(cfg.ingest.youtube_campaign_exceptions)
    return [(r["id"], r["login"]) for r in rows if cfg.ingest.youtube_all_campaigns or r["id"] in allowed]


def make_handlers(conn: sqlite3.Connection, cfg: Config, notify, http: httpx.Client) -> dict[str, jobs.Handler]:
    running: dict[int, subprocess.Popen] = {}

    async def handler(payload: dict) -> None:
        jobs.ensure_scheduled(conn, JOB, utcnow() + EVERY)
        for cid, channel in targets(conn, cfg):
            proc = running.get(cid)
            if proc is not None and proc.poll() is None:
                continue  # Aufnahme läuft schon
            try:
                vid = live_video(http, channel)
            except Exception as exc:
                log.warning("YouTube-Live-Prüfung %s: %s", channel, exc)
                continue
            if not vid:
                continue
            url = f"https://www.youtube.com/watch?v={vid}"
            running[cid] = subprocess.Popen(
                [sys.executable, str(ROOT / "scripts" / "youtube_live.py"), str(cid), url, "--minutes", "15"],
                cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            await notify(f"🔴 {channel} ist live auf YouTube – Aufnahme für Kampagne #{cid} gestartet.\n{url}", [])

    return {JOB: handler}


def schedule(conn: sqlite3.Connection) -> None:
    jobs.ensure_scheduled(conn, JOB, utcnow() + timedelta(minutes=1))
