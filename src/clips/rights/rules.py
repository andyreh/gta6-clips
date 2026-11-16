"""Maschinenlesbare Regeln einer Erlaubnis und das Ergebnis von rights.check."""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, Field

Platform = Literal["twitch", "kick", "youtube"]
TargetPlatform = Literal["tiktok", "youtube", "instagram", "snapchat"]
IngestMode = Literal["official", "recorder", "local_file"]
Kind = Literal["campaign", "direct_written", "direct_oauth", "public_statement"]

SOURCE_PLATFORMS: tuple[str, ...] = ("twitch", "kick", "youtube")
TARGET_PLATFORMS: tuple[str, ...] = ("tiktok", "youtube", "instagram", "snapchat")
INGEST_MODES: tuple[str, ...] = ("official", "recorder", "local_file")
LANGUAGES: tuple[str, ...] = ("de", "en")
KINDS: tuple[str, ...] = ("campaign", "direct_written", "direct_oauth", "public_statement")

# Bei mehreren passenden Erlaubnissen gewinnt die erste Art in dieser Reihenfolge.
KIND_PRIORITY = {"campaign": 0, "direct_oauth": 1, "direct_written": 2, "public_statement": 3}


class Rules(BaseModel):
    credit_required: bool = True
    credit_text: str | None = None
    required_hashtags: list[str] = Field(default_factory=list)
    required_description: str | None = None
    disclosure_required: bool = False
    forbidden: list[str] = Field(default_factory=list)
    translation_allowed: bool = False
    compilation_allowed: bool = False
    campaign_id: int | None = None
    kind: Kind | None = None


class Decision(BaseModel):
    allowed: bool
    permission_id: int | None = None
    rules: Rules | None = None
    reason: str


def json_list(value: str | None) -> list[str]:
    """Liest eine JSON-Liste aus der DB. Kaputte Werte ergeben eine leere Liste (also: verboten)."""
    if not value:
        return []
    try:
        data = json.loads(value)
    except (TypeError, ValueError):
        return []
    return [str(x) for x in data] if isinstance(data, list) else []
