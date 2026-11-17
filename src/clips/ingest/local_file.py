"""Lokale Datei als Quelle: für Tests und für Footage, das eine Kampagne selbst bereitstellt."""

from __future__ import annotations

import hashlib
import os
import shutil
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from clips.core import tools
from clips.core.audit import audit
from clips.core.config import Config
from clips.core.db import iso
from clips.ingest.media import stamp


def _fingerprint(src: Path) -> str:
    """Schneller Fingerabdruck auch für große Dateien: Größe + erste 16 MB."""
    h = hashlib.sha256(str(src.stat().st_size).encode())
    with open(src, "rb") as fh:
        h.update(fh.read(16 * 1024 * 1024))
    return h.hexdigest()[:12]


def register(
    conn: sqlite3.Connection, cfg: Config, streamer_id: int, src: Path, recorded_at: datetime, title: str | None = None,
    game: str = "Grand Theft Auto VI",
) -> int:
    """Legt die Datei als „Stream“ an. `recorded_at` = Wanduhrzeit des ersten Bilds (mit Zeitzone)."""
    if recorded_at.tzinfo is None:
        raise ValueError("recorded_at braucht eine Zeitzone")
    if not src.is_file():
        raise FileNotFoundError(src)
    s = conn.execute("SELECT * FROM streamers WHERE id = ?", (streamer_id,)).fetchone()
    if s is None:
        raise ValueError("Streamer nicht im Register")
    digest = _fingerprint(src)
    buffer_dir = cfg.data_path / "buffer" / f"local-{digest}"
    buffer_dir.mkdir(parents=True, exist_ok=True)
    target = buffer_dir / f"{stamp(recorded_at)}{src.suffix.lower()}"
    if not target.exists():
        try:
            os.link(src, target)  # gleiche Platte: kein Kopieren großer Dateien
        except OSError:
            shutil.copy2(src, target)
    dur = tools.duration(cfg, target)
    sid = f"file:{digest}"
    row = conn.execute("SELECT id FROM streams WHERE platform = ? AND platform_stream_id = ?", (s["platform"], sid)).fetchone()
    if row:
        return row["id"]
    cur = conn.execute(
        "INSERT INTO streams (streamer_id, platform, platform_stream_id, title, game, started_at, ended_at, "
        "buffer_dir, ingest_mode, last_seen_at) VALUES (?,?,?,?,?,?,?,?,'local_file',?)",
        (streamer_id, s["platform"], sid, title or src.name, game, iso(recorded_at),
         iso(recorded_at + timedelta(seconds=dur)), str(buffer_dir), iso(recorded_at)),
    )
    audit(conn, "andy", "ingest.local_file", f"stream:{cur.lastrowid}", "registered", details={"file": src.name})
    return cur.lastrowid
