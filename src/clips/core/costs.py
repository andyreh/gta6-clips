"""Kostenzähler und Kostenbremse (R9).

Preise in USD je 1 Mio. Tokens (Stand 16.11.2026, siehe docs/DECISIONS.md V9/V10).
Im laufenden Betrieb sind nur Haiku und Sonnet erlaubt, kein Opus.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from clips.core.config import Config
from clips.core.db import iso, utcnow


@dataclass(frozen=True)
class Price:
    input: float
    output: float
    cache_read: float
    cache_write: float


# Haiku: Preis gilt bis 100.000 Prompt-Tokens, darüber LONG_PROMPT_PRICES.
# Cache-Preise für Haiku sind eine Annahme (0,1x bzw. 1,25x Eingabe).
PRICES: dict[str, Price] = {
    "claude-haiku-5-5": Price(0.10, 0.50, 0.01, 0.125),
    "claude-sonnet-5-5": Price(2.00, 10.00, 0.20, 2.50),
}
LONG_PROMPT_PRICES: dict[str, tuple[int, Price]] = {
    "claude-haiku-5-5": (100_000, Price(0.50, 2.50, 0.05, 0.625)),
}
GROQ_USD_PER_HOUR = {"whisper-large-v3-turbo": 0.04}
GROQ_MIN_BILLED_S = 10

# Vorfilter darf nach Erreichen des Tageslimits weiterlaufen, aber nicht unbegrenzt.
PREFILTER_HARD_FACTOR = 1.5


class ModelNotAllowed(ValueError):
    pass


def ensure_allowed(model: str) -> None:
    if model not in PRICES:
        raise ModelNotAllowed(f"Modell im Betrieb nicht erlaubt: {model}")


def claude_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> float:
    ensure_allowed(model)
    price = PRICES[model]
    prompt_total = input_tokens + cache_read_tokens + cache_write_tokens
    if model in LONG_PROMPT_PRICES and prompt_total > LONG_PROMPT_PRICES[model][0]:
        price = LONG_PROMPT_PRICES[model][1]
    return (
        input_tokens * price.input
        + output_tokens * price.output
        + cache_read_tokens * price.cache_read
        + cache_write_tokens * price.cache_write
    ) / 1_000_000


def groq_usd(model: str, audio_seconds: float) -> float:
    billed = max(audio_seconds, GROQ_MIN_BILLED_S)
    return GROQ_USD_PER_HOUR[model] * billed / 3600


def record(
    conn: sqlite3.Connection,
    cfg: Config,
    model: str,
    purpose: str,
    usd: float,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    audio_seconds: float = 0,
    at: datetime | None = None,
) -> float:
    eur = usd * cfg.costs.usd_to_eur
    conn.execute(
        "INSERT INTO costs (at, model, purpose, input_tokens, output_tokens, cache_read_tokens, "
        "cache_write_tokens, audio_seconds, usd, eur) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            iso(at or utcnow()),
            model,
            purpose,
            input_tokens,
            output_tokens,
            cache_read_tokens,
            cache_write_tokens,
            audio_seconds,
            usd,
            eur,
        ),
    )
    return eur


def record_claude_usage(
    conn: sqlite3.Connection, cfg: Config, model: str, purpose: str, usage, at: datetime | None = None
) -> float:
    """Nimmt ein `usage`-Objekt der Anthropic-Antwort entgegen."""
    inp = getattr(usage, "input_tokens", 0) or 0
    out = getattr(usage, "output_tokens", 0) or 0
    cr = getattr(usage, "cache_read_input_tokens", 0) or 0
    cw = getattr(usage, "cache_creation_input_tokens", 0) or 0
    usd = claude_usd(model, inp, out, cr, cw)
    return record(conn, cfg, model, purpose, usd, inp, out, cr, cw, at=at)


def _day_bounds_utc(cfg: Config, now: datetime) -> tuple[str, str]:
    tz = ZoneInfo(cfg.timezone)
    local = now.astimezone(tz)
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return iso(start), iso(start + timedelta(days=1))


def spent_today_eur(conn: sqlite3.Connection, cfg: Config, now: datetime | None = None) -> float:
    lo, hi = _day_bounds_utc(cfg, now or utcnow())
    row = conn.execute(
        "SELECT COALESCE(SUM(eur), 0) AS s FROM costs WHERE at >= ? AND at < ?", (lo, hi)
    ).fetchone()
    return float(row["s"])


def daily_limit(cfg: Config, now: datetime | None = None) -> float:
    """Tageslimit in €; ein befristetes boost_limit_eur gilt bis einschließlich boost_until (Ortszeit), extra_eur kommt
    für einzelne Tage obendrauf."""
    c = cfg.costs
    today = (now or utcnow()).astimezone(ZoneInfo(cfg.timezone)).date()
    base = c.daily_limit_eur
    if c.boost_limit_eur is not None and c.boost_until is not None and today <= c.boost_until:
        base = c.boost_limit_eur
    return base + c.extra_eur.get(today, 0.0)


def chief_call_cap(cfg: Config, now: datetime | None = None) -> int:
    """Obergrenze Chefredakteur-Aufrufe, mitwachsend mit dem befristeten Limit."""
    return round(cfg.editor.max_chief_calls_per_day * daily_limit(cfg, now) / cfg.costs.daily_limit_eur)


def may_spend(
    conn: sqlite3.Connection, cfg: Config, purpose: str, now: datetime | None = None
) -> bool:
    """Ab dem Tageslimit nur noch Vorfilter; ab dem 1,5-fachen gar nichts mehr."""
    spent = spent_today_eur(conn, cfg, now)
    limit = daily_limit(cfg, now)
    if purpose == "prefilter":
        return spent < limit * PREFILTER_HARD_FACTOR
    return spent < limit
