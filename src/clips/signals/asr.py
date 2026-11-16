"""Transkription nur auf Kandidatenfenstern (Groq Whisper Turbo, Wortzeiten). Ohne GROQ_API_KEY: None."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import httpx

from clips.core import costs
from clips.core.config import Config, secret

URL = "https://api.groq.com/openai/v1/audio/transcriptions"


def transcribe(conn: sqlite3.Connection, cfg: Config, wav: Path, language: str | None, seconds: float,
               http: httpx.Client) -> dict | None:
    key = secret("GROQ_API_KEY")
    if not key or cfg.transcription.provider != "groq":
        return None
    data = {"model": cfg.transcription.model, "response_format": "verbose_json",
            "timestamp_granularities[]": "word", "temperature": "0"}
    if language in ("de", "en"):
        data["language"] = language
    with open(wav, "rb") as fh:
        r = http.post(URL, headers={"Authorization": f"Bearer {key}"}, data=data,
                      files={"file": (wav.name, fh, "audio/wav")}, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"Groq: HTTP {r.status_code}")
    body = r.json()
    costs.record(conn, cfg, cfg.transcription.model, "asr", costs.groq_usd(cfg.transcription.model, seconds),
                 audio_seconds=seconds)
    words = [{"w": w["word"].strip(), "s": round(w["start"], 2), "e": round(w["end"], 2)} for w in body.get("words") or []]
    return {"text": body.get("text", "").strip(), "words": words, "language": body.get("language")}
