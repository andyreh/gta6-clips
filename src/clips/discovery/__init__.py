"""Discovery (M3): wer streamt gerade GTA 6, wen dürfen wir clippen, wen fragen wir an."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class LiveStream(BaseModel):
    platform: str  # twitch | kick
    stream_id: str
    user_id: str
    login: str
    display_name: str
    title: str
    viewer_count: int
    language: str | None
    started_at: datetime
    game: str | None


class ApiError(RuntimeError):
    pass
