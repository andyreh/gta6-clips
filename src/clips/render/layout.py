"""Layouts (split_facecam, gameplay_blurpad, gameplay_crop) und Facecam-/Chat-Erkennung per Sonnet.

Die Erkennung läuft einmal je Streamer und wird 30 Minuten lang in `streamers.layout_json` wiederverwendet.
Ein erkanntes Chatfenster wird immer aus dem Gameplay-Ausschnitt herausgeschnitten.
"""

from __future__ import annotations

import json
import random
import sqlite3
from datetime import timedelta

from pydantic import BaseModel, ConfigDict, Field

from clips.core.config import ROOT, Config
from clips.core.db import iso, parse_iso, utcnow
from clips.editor.llm import LLM

LAYOUTS = ("split_facecam", "gameplay_blurpad", "gameplay_crop")
LAYOUT_WEIGHTS = {"split_facecam": 0.5, "gameplay_blurpad": 0.3, "gameplay_crop": 0.2}
RECHECK = timedelta(minutes=30)


class Box(BaseModel):
    model_config = ConfigDict(extra="forbid")
    found: bool
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(ge=0, le=1)
    h: float = Field(ge=0, le=1)


class Regions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    facecam: Box
    chat: Box


_box = {"type": "object", "properties": {k: {"type": "number"} for k in ("x", "y", "w", "h")} | {"found": {"type": "boolean"}},
        "required": ["found", "x", "y", "w", "h"], "additionalProperties": False}
REGIONS_SCHEMA = {"type": "object", "properties": {"facecam": _box, "chat": _box},
                  "required": ["facecam", "chat"], "additionalProperties": False}


def detect_regions(conn: sqlite3.Connection, cfg: Config, llm: LLM, streamer_id: int, frame_b64: str) -> Regions | None:
    row = conn.execute("SELECT layout_json FROM streamers WHERE id = ?", (streamer_id,)).fetchone()
    if row and row["layout_json"]:
        cached = json.loads(row["layout_json"])
        if utcnow() - parse_iso(cached["detected_at"]) < RECHECK:
            return Regions.model_validate(cached["regions"])
    regions = llm.structured(
        model=cfg.editor.chief_model, purpose="facecam", system=(ROOT / "prompts" / "facecam.md").read_text(encoding="utf-8"),
        schema=REGIONS_SCHEMA, out=Regions, effort="low", max_tokens=1500,
        content=[{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": frame_b64}},
                 {"type": "text", "text": "Finde facecam und chat."}],
    )
    if regions:
        conn.execute("UPDATE streamers SET layout_json = ? WHERE id = ?",
                     (json.dumps({"detected_at": iso(utcnow()), "regions": regions.model_dump()}), streamer_id))
    return regions


def gameplay_rect(regions: Regions | None) -> tuple[float, float, float, float]:
    """Normalisiertes Gameplay-Rechteck ohne Chatfenster (x, y, w, h)."""
    if not regions or not regions.chat.found or regions.chat.w < 0.05:
        return 0.0, 0.0, 1.0, 1.0
    c = regions.chat
    if c.x + c.w / 2 >= 0.5:  # Chat rechts → bis zum Chat
        return 0.0, 0.0, max(c.x, 0.4), 1.0
    left = min(c.x + c.w, 0.6)
    return left, 0.0, 1.0 - left, 1.0


FULL_CAM_AREA = 0.35  # Kamera füllt das Bild (IRL, Talk, Videoanruf): geteiltes Layout zeigt das Gesicht doppelt


def choose_layout(recommended: str | None, regions: Regions | None, seed: int) -> str:
    if regions and regions.facecam.found and regions.facecam.w * regions.facecam.h > FULL_CAM_AREA:
        return "gameplay_crop"
    has_face = bool(regions and regions.facecam.found and regions.facecam.w > 0.05 and regions.facecam.h > 0.05)
    if recommended in LAYOUTS and (recommended != "split_facecam" or has_face):
        return recommended
    options = {k: v for k, v in LAYOUT_WEIGHTS.items() if k != "split_facecam" or has_face}
    rnd = random.Random(seed)
    return rnd.choices(list(options), weights=list(options.values()))[0]


def facecam_rect(regions: Regions, aspect: float) -> tuple[float, float, float, float]:
    """Facecam-Rechteck (normalisiert, auf Quellbild 16:9 bezogen) auf das Seitenverhältnis des Panels erweitern."""
    f = regions.facecam
    src_aspect = 16 / 9
    cx, cy = f.x + f.w / 2, f.y + f.h / 2
    w, h = f.w * 1.1, f.h * 1.1
    if (w * src_aspect) / h < aspect:
        w = h * aspect / src_aspect
    else:
        h = w * src_aspect / aspect
    w, h = min(w, 1.0), min(h, 1.0)
    x = min(max(cx - w / 2, 0.0), 1.0 - w)
    y = min(max(cy - h / 2, 0.0), 1.0 - h)
    return x, y, w, h
