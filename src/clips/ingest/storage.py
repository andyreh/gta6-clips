"""Plattenwächter: Ringpuffer kürzen, bei wenig Platz aufräumen bzw. Aufnahme pausieren, alte Clips löschen."""

from __future__ import annotations

import shutil
import re
import subprocess
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path

from clips.core import flags
from clips.core.config import Config
from clips.core.db import utcnow
from clips.ingest.media import parse_stamp

INGEST_PAUSE = "ingest_pause"
KEEP_RECENT = timedelta(minutes=10)  # die jüngsten Minuten nie anfassen


def free_pct(path: Path) -> float:
    path.mkdir(parents=True, exist_ok=True)
    u = shutil.disk_usage(path)
    return 100.0 * u.free / u.total


def buffer_root(cfg: Config) -> Path:
    return cfg.data_path / "buffer"


def _recorder_segments(cfg: Config) -> list[tuple[datetime, Path]]:
    root = buffer_root(cfg)
    if not root.exists():
        return []
    out = []
    for d in root.iterdir():
        if d.is_dir() and not d.name.startswith("local-"):
            out += [(t, p) for p in d.iterdir() if (t := parse_stamp(p.name))]
    return sorted(out)


def prune_ring(cfg: Config, now: datetime | None = None) -> int:
    """Löscht Mitschnitt-Segmente, die älter als `ingest.buffer_hours` sind."""
    cutoff = (now or utcnow()) - timedelta(hours=cfg.ingest.buffer_hours)
    n = 0
    for t, p in _recorder_segments(cfg):
        if t < cutoff:
            p.unlink(missing_ok=True)
            n += 1
    return n


def prune_clips(cfg: Config, now: float | None = None) -> int:
    """Fertige Clips nach `clip_retention_days`: mit `archive_dir` nach iCloud Drive verschieben und den lokalen Platz
    freigeben (`brctl evict`, „Mac-Speicher optimieren“), sonst löschen."""
    root = cfg.data_path / "clips"
    if not root.exists():
        return 0
    cutoff = (now or time.time()) - cfg.storage.clip_retention_days * 86400
    archive = Path(cfg.storage.archive_dir).expanduser() if cfg.storage.archive_dir else None
    n = 0
    for p in root.rglob("*"):
        if not (p.is_file() and p.stat().st_mtime < cutoff):
            continue
        if archive and p.suffix.lower() == ".mp4":
            target = archive / p.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), target)
            subprocess.run(["brctl", "evict", str(target)], capture_output=True, check=False)
        else:
            p.unlink(missing_ok=True)
        n += 1
    return n


def prune_work(cfg: Config, conn: sqlite3.Connection) -> int:
    """Zwischendateien (Kandidaten-Videos, Standbilder) entscheiden Kandidaten löschen – reiner Cache."""
    keep = {r[0] for r in conn.execute("SELECT id FROM candidates WHERE status IN ('new', 'approved_for_render')")}
    n = 0
    for p in (cfg.data_path / "work").glob("cand-*"):
        m = re.match(r"cand-(\d+)", p.name)
        if m and int(m.group(1)) not in keep and p.is_file():
            p.unlink(missing_ok=True)
            n += 1
    return n


def enforce(conn: sqlite3.Connection, cfg: Config, now: datetime | None = None, free=None) -> str:
    """Gibt 'ok', 'pruned' oder 'paused' zurück. `free` ist für Tests ersetzbar."""
    now = now or utcnow()
    free = free or (lambda: free_pct(cfg.data_path))
    prune_ring(cfg, now)
    prune_clips(cfg)
    prune_work(cfg, conn)
    state = "ok"
    if free() < cfg.storage.min_free_pct_prune:
        for t, p in _recorder_segments(cfg):
            if t > now - KEEP_RECENT or free() >= cfg.storage.min_free_pct_prune + 2:
                break
            p.unlink(missing_ok=True)
            state = "pruned"
    paused = flags.is_set(conn, INGEST_PAUSE)
    if free() < cfg.storage.min_free_pct_pause:
        if not paused:
            flags.set_flag(conn, INGEST_PAUSE, True, "storage")
        return "paused"
    if paused and free() >= cfg.storage.min_free_pct_pause + 2:
        flags.set_flag(conn, INGEST_PAUSE, False, "storage")
    return state
