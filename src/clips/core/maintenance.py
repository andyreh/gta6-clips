"""Betrieb (M11): tägliches DB-Backup (7 Stück) und launchd-Dienst für den Autostart auf dem Mac."""

from __future__ import annotations

import plistlib
import sqlite3
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from clips.core import jobs
from clips.core.config import ROOT, Config
from clips.core.db import utcnow

BACKUP_JOB = "maintenance.backup"
LABEL = "com.andy.gta6clips"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
KEEP = 7


def backup(conn: sqlite3.Connection, cfg: Config) -> Path:
    d = cfg.data_path / "backups"
    d.mkdir(parents=True, exist_ok=True)
    target = d / f"clips-{datetime.now(ZoneInfo(cfg.timezone)):%Y%m%d}.db"
    dst = sqlite3.connect(target)
    with dst:
        conn.backup(dst)
    dst.close()
    for old in sorted(d.glob("clips-*.db"))[:-KEEP]:
        old.unlink()
    return target


def next_backup(cfg: Config) -> datetime:
    tz = ZoneInfo(cfg.timezone)
    local = utcnow().astimezone(tz)
    t = datetime.combine(local.date(), time(4, 0), tz)
    return t if t > local else t + timedelta(days=1)


def make_handlers(conn: sqlite3.Connection, cfg: Config) -> dict[str, jobs.Handler]:
    async def handler(payload: dict) -> None:
        jobs.ensure_scheduled(conn, BACKUP_JOB, next_backup(cfg))
        backup(conn, cfg)

    return {BACKUP_JOB: handler}


def schedule(conn: sqlite3.Connection, cfg: Config) -> None:
    jobs.ensure_scheduled(conn, BACKUP_JOB, next_backup(cfg))


def plist_content(cfg: Config) -> bytes:
    logs = cfg.data_path / "logs"
    return plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": [str(ROOT / "clips"), "run"],
        "WorkingDirectory": str(ROOT),
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 30,
        "EnvironmentVariables": {
            "PATH": f"{Path.home()}/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
            "CLIPS_LOG_FILE": str(logs / "pipeline.log"),
        },
        "StandardOutPath": str(logs / "launchd.out.log"),
        "StandardErrorPath": str(logs / "launchd.err.log"),
    })
