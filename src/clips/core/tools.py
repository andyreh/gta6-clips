"""Externe Werkzeuge (ffmpeg, ffprobe) mit Pfad-Rückfall auf PATH."""

from __future__ import annotations

import json
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

from clips.core.config import Config


class ToolError(RuntimeError):
    pass


@lru_cache(maxsize=8)
def _resolve(preferred: str, fallback: str) -> str:
    if Path(preferred).is_file():
        return preferred
    found = shutil.which(preferred) or shutil.which(fallback)
    if not found:
        raise ToolError(f"{fallback} nicht gefunden")
    return found


def ffmpeg(cfg: Config) -> str:
    return _resolve(cfg.tools.ffmpeg, "ffmpeg")


def ffprobe(cfg: Config) -> str:
    return _resolve(cfg.tools.ffprobe, "ffprobe")


def run(args: list[str], timeout: float = 600) -> subprocess.CompletedProcess:
    proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise ToolError(f"{Path(args[0]).name} fehlgeschlagen ({proc.returncode}): {proc.stderr[-800:]}")
    return proc


def probe(cfg: Config, path: Path | str) -> dict:
    out = run([ffprobe(cfg), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)], 60)
    return json.loads(out.stdout)


def duration(cfg: Config, path: Path | str) -> float:
    return float(probe(cfg, path)["format"]["duration"])
