"""Layouts (split_facecam, gameplay_blurpad, gameplay_crop) und Facecam-/Chat-Erkennung per Sonnet.

Andy (18.11.): „im Hochformat muss alles Wichtige gut zu sehen sein“ und „man soll Streamer und Bildschirm
gleichzeitig gut sehen“. Deshalb:
- Facecam als Einblendung → immer geteiltes Bild: oben die Kamera, unten der Bildschirm **ohne** Kamera-Ecke und
  Chat, formatfüllend (von Andy am 18.11. als Standard abgenommen).
- Kamera füllt das Bild (IRL, Talk) → Hochkant-Ausschnitt, auf das Gesicht zentriert.
- Keine Kamera → ganzes Bild auf unscharfem Hintergrund. Kein blinder Mittelausschnitt mehr.
Die Erkennung läuft je Szene (Stream + 5-Minuten-Fenster); früher je Streamer, dann bekam ein Shop-Bildschirm die
Erkennung des Kamera-Clips davor.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import timedelta

from pydantic import BaseModel, ConfigDict, Field

from clips.core.config import ROOT, Config
from clips.core.db import iso, parse_iso, utcnow
from clips.editor.llm import LLM

LAYOUTS = ("split_facecam", "gameplay_blurpad", "gameplay_crop")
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


def detect_regions(conn: sqlite3.Connection, cfg: Config, llm: LLM, streamer_id: int, frame_b64: str,
                   scene: str | None = None) -> Regions | None:
    """`scene` (z. B. Stream + 5-Minuten-Fenster) begrenzt die Wiederverwendung auf dieselbe Szene."""
    row = conn.execute("SELECT layout_json FROM streamers WHERE id = ?", (streamer_id,)).fetchone()
    if row and row["layout_json"]:
        cached = json.loads(row["layout_json"])
        if utcnow() - parse_iso(cached["detected_at"]) < RECHECK and cached.get("scene") == scene:
            return Regions.model_validate(cached["regions"])
    regions = llm.structured(
        model=cfg.editor.chief_model, purpose="facecam", system=(ROOT / "prompts" / "facecam.md").read_text(encoding="utf-8"),
        schema=REGIONS_SCHEMA, out=Regions, effort="low", max_tokens=1500,
        content=[{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": frame_b64}},
                 {"type": "text", "text": "Finde facecam und chat."}],
    )
    if regions:
        conn.execute("UPDATE streamers SET layout_json = ? WHERE id = ?",
                     (json.dumps({"detected_at": iso(utcnow()), "scene": scene, "regions": regions.model_dump()}),
                      streamer_id))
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


def full_cam(regions: Regions | None) -> bool:
    return bool(regions and regions.facecam.found and regions.facecam.w * regions.facecam.h > FULL_CAM_AREA)


def choose_layout(recommended: str | None, regions: Regions | None, seed: int = 0) -> str:
    """`recommended` (Vorschlag der Redaktion) zählt nicht mehr: Sichtbarkeit von Streamer und Bildschirm geht vor."""
    if full_cam(regions):
        return "gameplay_crop"  # Ausschnitt aufs Gesicht zentriert
    has_face = bool(regions and regions.facecam.found and regions.facecam.w > 0.05 and regions.facecam.h > 0.05)
    if has_face:
        return "split_facecam"
    return "gameplay_blurpad"  # ganzes Bild: nichts Wichtiges fällt aus dem Hochformat


def _fit(rect: tuple[float, float, float, float], aspect: float) -> float:
    """Fläche (relativ zum 16:9-Quellbild) des größten Ausschnitts mit Seitenverhältnis `aspect` in `rect`."""
    w, h = rect[2] * 16 / 9, rect[3]
    if w <= 0 or h <= 0:
        return 0.0
    return min(w, h * aspect) * min(h, w / aspect)


def split_game_rect(regions: Regions | None, aspect: float) -> tuple[float, float, float, float]:
    """Gameplay für das untere Panel: ohne Chat und ohne die Facecam-Einblendung (sonst doppeltes Gesicht).

    Kandidaten links/rechts/oberhalb/unterhalb der Kamera; genommen wird der, in den der größte Ausschnitt mit dem
    Panel-Seitenverhältnis passt. Ist keiner groß genug (< 35 % Bildhöhe), bleibt das ganze Gameplay-Rechteck."""
    gx, gy, gw, gh = gameplay_rect(regions)
    if not regions or not regions.facecam.found:
        return gx, gy, gw, gh
    f = regions.facecam
    fx0, fy0 = max(f.x, gx), max(f.y, gy)
    fx1, fy1 = min(f.x + f.w, gx + gw), min(f.y + f.h, gy + gh)
    if fx1 <= fx0 or fy1 <= fy0:
        return gx, gy, gw, gh  # Kamera liegt im Chat-Bereich oder außerhalb
    options = [(gx, gy, fx0 - gx, gh), (fx1, gy, gx + gw - fx1, gh),
               (gx, gy, gw, fy0 - gy), (gx, fy1, gw, gy + gh - fy1)]
    best = max(options, key=lambda r: _fit(r, aspect))
    w = best[2] * 16 / 9
    crop_h = min(best[3], w / aspect)
    return best if crop_h >= 0.35 else (gx, gy, gw, gh)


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
