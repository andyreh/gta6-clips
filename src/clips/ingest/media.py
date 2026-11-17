"""Puffer aus Zeitstempel-Segmenten und präzises Ausschneiden nach Wanduhrzeit.

Jede Quelle (Mitschnitt, lokale Datei) legt ihre Dateien als `<YYYYmmddTHHMMSSZ>.<ext>` in einen
Pufferordner. Der Name ist die Startzeit in UTC; so lässt sich jeder Moment über die Uhrzeit finden.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from clips.core import tools
from clips.core.config import Config

SEG_RE = re.compile(r"^(\d{8}T\d{6}Z)\.(ts|mp4|mkv|mov)$")
MAX_GAP_S = 5.0


class MediaMissing(RuntimeError):
    pass


@dataclass(frozen=True)
class Segment:
    path: Path
    start: datetime
    end: datetime


def stamp(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def parse_stamp(name: str) -> datetime | None:
    m = SEG_RE.match(name)
    if not m:
        return None
    return datetime.strptime(m.group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


def segments(cfg: Config, buffer_dir: Path) -> list[Segment]:
    files = sorted((p, t) for p in buffer_dir.glob("*") if (t := parse_stamp(p.name)))
    out: list[Segment] = []
    for i, (path, start) in enumerate(files):
        if i + 1 < len(files):
            end = files[i + 1][1]
            # Lücke (Abbruch, Neustart): echte Länge statt nächstem Start
            if (end - start).total_seconds() > cfg.tools.segment_s + MAX_GAP_S:
                end = start + timedelta(seconds=_safe_duration(cfg, path, cfg.tools.segment_s))
        else:
            end = start + timedelta(seconds=_safe_duration(cfg, path, cfg.tools.segment_s))
        out.append(Segment(path, start, end))
    return out


def _safe_duration(cfg: Config, path: Path, default: float) -> float:
    try:
        return tools.duration(cfg, path)
    except Exception:  # Datei wird evtl. noch geschrieben
        return default


def covering(segs: list[Segment], start: datetime, end: datetime) -> list[Segment]:
    """Segmente, die [start, end] lückenlos abdecken – sonst MediaMissing."""
    chosen = [s for s in segs if s.end > start and s.start < end]
    if not chosen or chosen[0].start > start + timedelta(seconds=1) or chosen[-1].end < end - timedelta(seconds=1):
        raise MediaMissing(f"Puffer deckt {start:%H:%M:%S}–{end:%H:%M:%S} nicht ab")
    for a, b in zip(chosen, chosen[1:]):
        if (b.start - a.end).total_seconds() > MAX_GAP_S:
            raise MediaMissing(f"Lücke im Puffer bei {a.end:%H:%M:%S}")
    return chosen


def _input_args(chosen: list[Segment], start: datetime, listing: Path) -> list[str]:
    """Eingabe für ffmpeg: Eine Datei → direkt springen (-ss vor -i, schnell und bei Neu-Kodierung bildgenau).
    Mehrere kurze Segmente → Verkettungsliste, Sprung als Ausgabe-Option (dekodiert höchstens ein Segment)."""
    offset = max((start - chosen[0].start).total_seconds(), 0)
    if len(chosen) == 1:
        return ["-ss", f"{offset:.3f}", "-i", str(chosen[0].path.resolve())]
    listing.write_text("".join(f"file '{s.path.resolve()}'\n" for s in chosen), encoding="utf-8")
    return ["-f", "concat", "-safe", "0", "-i", str(listing), "-ss", f"{offset:.3f}"]


def extract(cfg: Config, buffer_dir: Path, start: datetime, end: datetime, out: Path) -> Path:
    """Schneidet [start, end] bildgenau heraus (H.264/AAC), auch über Segmentgrenzen."""
    if end <= start:
        raise ValueError("Ende vor Anfang")
    chosen = covering(segments(cfg, buffer_dir), start, end)
    out.parent.mkdir(parents=True, exist_ok=True)
    listing = out.with_suffix(".concat.txt")
    try:
        tools.run([
            tools.ffmpeg(cfg), "-hide_banner", "-loglevel", "error", "-y",
            *_input_args(chosen, start, listing), "-t", f"{(end - start).total_seconds():.3f}",
            "-map", "0:v:0", "-map", "0:a:0?",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out),
        ], timeout=300)
    finally:
        listing.unlink(missing_ok=True)
    return out


def extract_audio(cfg: Config, buffer_dir: Path, start: datetime, end: datetime, out: Path, rate: int = 16000) -> Path:
    """Mono-Audio für Signale und Transkription."""
    chosen = covering(segments(cfg, buffer_dir), start, end)
    out.parent.mkdir(parents=True, exist_ok=True)
    listing = out.with_suffix(".concat.txt")
    try:
        tools.run([
            tools.ffmpeg(cfg), "-hide_banner", "-loglevel", "error", "-y",
            *_input_args(chosen, start, listing), "-t", f"{(end - start).total_seconds():.3f}",
            "-vn", "-ac", "1", "-ar", str(rate), str(out),
        ], timeout=300)
    finally:
        listing.unlink(missing_ok=True)
    return out
