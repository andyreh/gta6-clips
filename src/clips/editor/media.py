"""Material eines Kandidaten besorgen: Video des Fensters, Audio für die Transkription, Standbilder."""

from __future__ import annotations

import base64
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import httpx

from clips.core import tools
from clips.core.config import Config, secret
from clips.ingest import media
from clips.ingest.official_twitch import EditorClient

FRAME_OFFSETS = ("start", 1.0, 3.0, 7.0, "mid", "end")


def work_dir(cfg: Config) -> Path:
    d = cfg.data_path / "work"
    d.mkdir(parents=True, exist_ok=True)
    return d


def acquire(conn: sqlite3.Connection, cfg: Config, cand: sqlite3.Row, stream: sqlite3.Row,
            http: httpx.Client | None = None) -> Path:
    """Video des Kandidatenfensters (Querformat). Beim offiziellen Weg liegt das Hochformat daneben."""
    out = work_dir(cfg) / f"cand-{cand['id']}.mp4"
    if out.exists():
        return out
    start = datetime.fromtimestamp(cand["t_start"], UTC)
    end = datetime.fromtimestamp(cand["t_end"], UTC)
    if stream["ingest_mode"] in ("recorder", "local_file"):
        try:
            if not stream["buffer_dir"]:
                raise media.MediaMissing("kein Puffer (VOD-Stream)")
            return media.extract(cfg, Path(stream["buffer_dir"]), start, end, out)
        except media.MediaMissing:
            if stream["ingest_mode"] != "recorder" or stream["platform"] != "twitch":
                raise
            from clips.ingest.vod_backfill import fetch_window  # Puffer-Lücke → Moment aus dem VOD

            return fetch_window(conn, cfg, stream, start, end, out, http)
    if stream["ingest_mode"] == "official" and stream["platform"] == "twitch":
        uid = conn.execute("SELECT platform_user_id FROM streamers WHERE id = ?", (stream["streamer_id"],)).fetchone()[0]
        client = EditorClient(cfg, http or httpx.Client(timeout=60), secret("TWITCH_CLIENT_ID"), secret("TWITCH_CLIENT_SECRET"))
        got = client.fetch_moment(uid, datetime.fromisoformat(stream["started_at"].replace("Z", "+00:00")),
                                  start, end, work_dir(cfg), f"GTA 6 Moment {cand['id']}")
        got["landscape"].rename(out)
        if "portrait" in got:
            got["portrait"].rename(work_dir(cfg) / f"cand-{cand['id']}-portrait.mp4")
        return out
    raise media.MediaMissing(f"keine Quelle für Ingest-Modus {stream['ingest_mode']}")


def audio_wav(cfg: Config, video: Path) -> Path:
    out = video.with_suffix(".wav")
    if not out.exists():
        tools.run([tools.ffmpeg(cfg), "-hide_banner", "-loglevel", "error", "-y", "-i", str(video),
                   "-vn", "-ac", "1", "-ar", "16000", str(out)])
    return out


def frames(cfg: Config, video: Path, long_edge: int = 768) -> list[tuple[str, str]]:
    """Sechs Standbilder als (Beschriftung, Base64-JPEG): Start, +1 s, +3 s, +7 s, Mitte, Ende."""
    dur = tools.duration(cfg, video)
    out = []
    for o in FRAME_OFFSETS:
        t = {"start": 0.0, "mid": dur / 2, "end": max(dur - 0.5, 0.0)}.get(o, o)
        if t >= dur:
            continue
        if isinstance(o, str):
            label = {"start": "Start (0 s)", "mid": f"Mitte ({dur / 2:.0f} s)", "end": f"Ende ({dur:.0f} s)"}[o]
        else:
            label = f"+{o:.0f} s"
        jpg = video.with_name(f"{video.stem}-f{len(out)}.jpg")
        tools.run([tools.ffmpeg(cfg), "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video),
                   "-frames:v", "1", "-vf", f"scale='if(gt(iw,ih),{long_edge},-2)':'if(gt(iw,ih),-2,{long_edge})'",
                   "-q:v", "4", str(jpg)])
        out.append((label, base64.standard_b64encode(jpg.read_bytes()).decode()))
    return out
