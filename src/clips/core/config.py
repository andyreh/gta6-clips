"""Konfiguration aus config/config.yaml (Werte) und .env (Geheimnisse)."""

from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG = ROOT / "config" / "config.yaml"

SECRET_ENV_VARS = (
    "ANTHROPIC_API_KEY",
    "TWITCH_CLIENT_ID",
    "TWITCH_CLIENT_SECRET",
    "KICK_CLIENT_ID",
    "KICK_CLIENT_SECRET",
    "ZERNIO_API_KEY",
    "GROQ_API_KEY",
    "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_CHAT_ID",
    "WHOP_USER_TOKEN",
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IngestCfg(_Strict):
    allow_recorder: bool = False
    buffer_hours: float = 2
    max_parallel: int = 3
    reserved_direct_slots: int = 1
    allow_youtube_download: bool = False
    # Ausnahmen von „kein YouTube-Download“, nur mit Andys ausdrücklicher Freigabe je Kampagne (scripts/youtube_live.py)
    youtube_campaign_exceptions: list[int] = Field(default_factory=list)
    # Andy (18.11., abends): YouTube-Livestreams aller aktiven Kampagnen automatisch aufnehmen (Kampagne = Erlaubnis)
    youtube_all_campaigns: bool = False


class SignalsCfg(_Strict):
    weights: dict[str, float]
    min_peak_gap_s: int = 45
    window: tuple[int, int] = (-30, 15)
    chat_lag_s: int = 7          # Zuschauer sehen den Stream verzögert und reagieren mit Abstand
    min_score: float = 1.5       # Mindestwert des fusionierten Signals für einen Kandidaten
    zscore_window_s: int = 1200  # gleitendes 20-Minuten-Fenster
    min_history_s: int = 180
    detect_delay_s: int = 90     # erst auswerten, wenn Segmente fertig und Chat nachgelaufen ist


class EditorCfg(_Strict):
    prefilter_model: str = "claude-haiku-5-5"
    chief_model: str = "claude-sonnet-5-5"
    min_score: int = 70
    campaign_min_score: int = 70
    max_chief_calls_per_day: int = 60
    # Chefredakteur (Sonnet, ~2 Cent) nur ab dieser Vorfilter-Schätzung (Haiku). Am 18.11. kam kein Kandidat unter 60 durch.
    prefilter_min_score: int = 0
    # Haiku prüft die Standbilder vor Sonnet auf sichtbares GTA-Gameplay (20.11.)
    visual_check: bool = True


class GateCfg(_Strict):
    cutscene_max: float = 0.3
    spoiler_max: float = 0.3
    other_risk_max: float = 0.5
    no_violence_first_s: int = 15
    # Auto-Modus nur für Kampagnen-Clips: ab so vielen Freigaben in Folge ohne Ablehnung (Andy, 18.11.)
    campaign_auto_after: int = 10


class RenderCfg(_Strict):
    fps: int = 30
    lufs: float = -14
    target_len_s: tuple[int, int] = (18, 45)
    hard_len_s: tuple[int, int] = (8, 60)
    caption_styles: list[str] = Field(default_factory=lambda: ["a", "b", "c"])


class PacingCfg(_Strict):
    warmup_days: int = 7
    start_per_day: int = 5
    # Höchstwert nach dem Anlauf je Plattform; Instagram drosselt Reichweite bei vielen Reels pro Tag
    max_per_day: dict[str, int] = Field(default_factory=lambda: {"tiktok": 12, "youtube": 8, "instagram": 4})
    default_max_per_day: int = 8
    min_gap_minutes: int = 30
    jitter_minutes: int = 10


class CostsCfg(_Strict):
    daily_limit_eur: float = 3.0
    usd_to_eur: float = 0.92
    boost_limit_eur: float | None = None  # befristet höheres Tageslimit
    boost_until: date | None = None  # letzter Tag (Ortszeit) mit boost_limit_eur
    extra_eur: dict[date, float] = {}  # einmaliger Zuschlag auf das Tageslimit je Tag (Ortszeit)
    warn_at: list[float] = [0.5, 0.75, 0.9, 1.0]  # Telegram-Warnstufen als Anteil des Tageslimits


class StorageCfg(_Strict):
    clip_retention_days: int = 14
    # Fertige Clips nach Ablauf in die Cloud statt löschen (Andy, 18.11.); leer = löschen wie bisher
    archive_dir: str = ""
    min_free_pct_pause: float = 8
    min_free_pct_prune: float = 15


class TranscriptionCfg(_Strict):
    provider: Literal["groq", "local"] = "groq"
    model: str = "whisper-large-v3-turbo"


class OutreachCfg(_Strict):
    languages: list[str] = Field(default_factory=lambda: ["de"])
    min_viewers: int = 300
    max_viewers: int = 5000
    report_hour: int = 10
    # Vor dem Release: auch deutsche GTA-V-Streamer anfragen (wechseln am Launch zu GTA 6)
    signature: str = "Andy"
    impressum_url: str = ""  # sobald vorhanden eintragen; erscheint dann im Gruß
    extra_twitch_games: list[str] = Field(default_factory=list)
    extra_kick_categories: list[str] = Field(default_factory=list)


class DiscoveryCfg(_Strict):
    twitch_game: str = "Grand Theft Auto VI"
    kick_categories: list[str] = Field(default_factory=lambda: ["Grand Theft Auto VI"])
    interval_s: int = 120
    gta_only: bool = True
    max_outreach_pages: int = 10
    outreach: OutreachCfg = Field(default_factory=OutreachCfg)


class RadarCfg(_Strict):
    report_hour: int = 16   # Berliner Zeit; vor dem EN-Abend
    top_n: int = 40         # so viele Clips gehen in die Auswertung
    min_views: int = 200


class PublishCfg(_Strict):
    live: bool = False
    quiet_hours: dict[str, tuple[int, int]] = Field(default_factory=lambda: {"de": (1, 7), "en": (6, 13)})
    submission_reminder_min: int = 10


class TelegramCfg(_Strict):
    daily_report_hour: int = 21


class ToolsCfg(_Strict):
    ffmpeg: str = "ffmpeg"
    ffprobe: str = "ffprobe"
    streamlink_quality: str = "best"
    segment_s: int = 60


class JobsCfg(_Strict):
    max_attempts: int = 5
    backoff_base_s: float = 30
    poll_interval_s: float = 2
    timeout_s: float = 1800  # danach gilt ein Job als hängend und wird neu versucht
    # Schwere Jobs (Redaktion, Rendern) laufen in einer eigenen Spur, damit Einlesen und Signale nie warten
    heavy_kinds: list[str] = ["editor.candidate", "render.candidate"]


class Config(_Strict):
    mode: Literal["review", "auto"] = "review"
    release_at: datetime
    timezone: str = "Europe/Berlin"
    data_dir: Path = Path("data")
    ingest: IngestCfg = Field(default_factory=IngestCfg)
    signals: SignalsCfg
    editor: EditorCfg = Field(default_factory=EditorCfg)
    gate: GateCfg = Field(default_factory=GateCfg)
    render: RenderCfg = Field(default_factory=RenderCfg)
    pacing: PacingCfg = Field(default_factory=PacingCfg)
    costs: CostsCfg = Field(default_factory=CostsCfg)
    storage: StorageCfg = Field(default_factory=StorageCfg)
    transcription: TranscriptionCfg = Field(default_factory=TranscriptionCfg)
    discovery: DiscoveryCfg = Field(default_factory=DiscoveryCfg)
    publish: PublishCfg = Field(default_factory=PublishCfg)
    radar: RadarCfg = Field(default_factory=RadarCfg)
    telegram: TelegramCfg = Field(default_factory=TelegramCfg)
    tools: ToolsCfg = Field(default_factory=ToolsCfg)
    jobs: JobsCfg = Field(default_factory=JobsCfg)

    @property
    def data_path(self) -> Path:
        return self.data_dir if self.data_dir.is_absolute() else ROOT / self.data_dir

    @property
    def db_path(self) -> Path:
        return self.data_path / "clips.db"


def load_config(path: Path | str | None = None) -> Config:
    path = Path(path or os.environ.get("CLIPS_CONFIG", DEFAULT_CONFIG))
    with open(path, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    cfg = Config.model_validate(raw)
    if cfg.release_at.tzinfo is None:
        raise ValueError("release_at braucht eine Zeitzone")
    return cfg


def load_env() -> None:
    """Lädt .env in die Prozessumgebung (überschreibt keine gesetzten Variablen)."""
    load_dotenv(ROOT / ".env", override=False)


def secret(name: str) -> str | None:
    if name not in SECRET_ENV_VARS:
        raise KeyError(f"unbekannte Geheimnis-Variable: {name}")
    value = os.environ.get(name, "").strip()
    return value or None
