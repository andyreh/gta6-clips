"""Lautheit pro Sekunde (EBU R128, momentane Lautheit) aus fertigen Puffer-Segmenten."""

from __future__ import annotations

import re
import sqlite3
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from clips.core import tools
from clips.core.config import Config
from clips.core.db import iso
from clips.ingest.media import parse_stamp

FRAME = re.compile(r"t:\s*([\d.]+)\s+TARGET:.*?M:\s*(-?[\d.]+|-inf)")
SILENCE = -70.0


def loudness_per_second(cfg: Config, path: Path) -> dict[int, float]:
    """Sekunde ab Dateibeginn → höchste momentane Lautheit (LUFS) in dieser Sekunde."""
    proc = subprocess.run(
        [tools.ffmpeg(cfg), "-hide_banner", "-nostats", "-i", str(path), "-vn",
         "-af", "ebur128=framelog=info", "-f", "null", "-"],
        capture_output=True, text=True, timeout=300,
    )
    out: dict[int, float] = {}
    for m in FRAME.finditer(proc.stderr):
        t = float(m.group(1))
        val = SILENCE if m.group(2) == "-inf" else max(float(m.group(2)), SILENCE)
        sec = int(t - 1e-6)  # ebur128 meldet das Ende des 100-ms-Blocks
        out[sec] = max(out.get(sec, SILENCE), val)
    return out


def process_new_segments(conn: sqlite3.Connection, cfg: Config, stream_id: int, buffer_dir: Path, include_last: bool = False) -> int:
    """Wertet jedes fertige Segment genau einmal aus. Das jüngste (wird noch geschrieben) bleibt liegen."""
    files = sorted((p, t) for p in buffer_dir.glob("*") if (t := parse_stamp(p.name)))
    if not include_last:
        files = files[:-1]
    done = {r["path"] for r in conn.execute("SELECT path FROM processed_segments WHERE stream_id = ?", (stream_id,))}
    n = 0
    for path, start in files:
        if str(path) in done:
            continue
        base = int(start.timestamp())
        rows = [(stream_id, base + s, v) for s, v in loudness_per_second(cfg, path).items()]
        conn.executemany(
            "INSERT INTO signal_seconds (stream_id, t, audio) VALUES (?,?,?) "
            "ON CONFLICT(stream_id, t) DO UPDATE SET audio = excluded.audio",
            rows,
        )
        conn.execute("INSERT OR IGNORE INTO processed_segments (path, stream_id, processed_at) VALUES (?,?,?)",
                     (str(path), stream_id, iso(datetime.now(UTC))))
        n += 1
    return n
