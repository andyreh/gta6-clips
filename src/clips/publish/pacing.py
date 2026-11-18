"""Posting-Takt je Konto: Warm-up-Rampe (5 pro Tag → Plattform-Höchstwert über 7 Tage; TikTok 12, YouTube 8,
Instagram 4), Mindestabstand 30 min + Streuung, Ruhezeiten je Sprache."""

from __future__ import annotations

import random
import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from clips.core.config import Config
from clips.core.db import iso, parse_iso, utcnow


def daily_cap(cfg: Config, account: sqlite3.Row, now: datetime) -> int:
    p = cfg.pacing
    started = parse_iso(account["warmup_started_at"]) if account["warmup_started_at"] else now
    days = max(0, (now - started).days)
    top = p.max_per_day.get(account["platform"], p.default_max_per_day)
    start = min(p.start_per_day, top)
    cap = start + round((top - start) * min(days, p.warmup_days) / p.warmup_days)
    if account["daily_cap"]:
        cap = min(cap, account["daily_cap"])
    return cap


def _in_quiet(cfg: Config, lang: str, t: datetime) -> bool:
    lo, hi = cfg.publish.quiet_hours.get(lang, (0, 0))
    h = t.astimezone(ZoneInfo(cfg.timezone)).hour
    return lo <= h < hi if lo < hi else (h >= lo or h < hi) if lo != hi else False


def next_slot(conn: sqlite3.Connection, cfg: Config, account: sqlite3.Row, now: datetime | None = None,
              rnd: random.Random | None = None) -> datetime:
    """Frühester erlaubter Zeitpunkt für den nächsten Post auf diesem Konto."""
    now = now or utcnow()
    rnd = rnd or random.Random()
    tz = ZoneInfo(cfg.timezone)
    last = conn.execute(
        "SELECT MAX(COALESCE(posted_at, scheduled_at)) FROM posts WHERE account_id = ? AND status IN ('scheduled','posted','sending')",
        (account["id"],),
    ).fetchone()[0]
    gap = timedelta(minutes=account["min_gap_minutes"] or cfg.pacing.min_gap_minutes)
    t = max(now, parse_iso(last) + gap + timedelta(minutes=rnd.uniform(0, cfg.pacing.jitter_minutes))) if last else now
    for _ in range(14 * 24):
        while _in_quiet(cfg, account["language"], t):
            t = (t + timedelta(hours=1)).replace(minute=rnd.randint(0, 20), second=0, microsecond=0)
        day_start = t.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0)
        n = conn.execute(
            "SELECT COUNT(*) FROM posts WHERE account_id = ? AND status IN ('scheduled','posted','sending') "
            "AND COALESCE(posted_at, scheduled_at) >= ? AND COALESCE(posted_at, scheduled_at) < ?",
            (account["id"], iso(day_start), iso(day_start + timedelta(days=1))),
        ).fetchone()[0]
        if n < daily_cap(cfg, account, t):
            return t
        t = day_start + timedelta(days=1, minutes=rnd.randint(0, 30))
    raise RuntimeError("kein freier Slot in 14 Tagen")
