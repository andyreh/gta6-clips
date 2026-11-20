"""Telegram-Warnungen, wenn das Claude-Tagesbudget Warnstufen erreicht (Andy, 20.11.).

Prüft alle 5 Minuten. Jede Stufe meldet sich höchstens einmal am Tag; der Stand liegt in `flags`
(überlebt Neustarts). Wird das Limit am selben Tag erhöht, melden sich die Stufen neu.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from clips.core import costs, jobs
from clips.core.config import Config
from clips.core.db import iso, utcnow

JOB = "costs.watch"
EVERY = timedelta(minutes=5)
FLAG = "budget_warned"


def _eur(v: float) -> str:
    return f"{v:.2f} €".replace(".", ",")


def _rate_per_h(conn: sqlite3.Connection, now: datetime) -> float:
    """Ausgaben der letzten Stunde (€/h) für die Hochrechnung."""
    row = conn.execute("SELECT COALESCE(SUM(eur), 0) FROM costs WHERE at >= ?", (iso(now - timedelta(hours=1)),))
    return float(row.fetchone()[0])


def message(cfg: Config, stage: float, spent: float, limit: float, rate: float, now: datetime) -> str:
    if stage >= costs.PREFILTER_HARD_FACTOR:
        return (f"⛔ Claude-Budget: {_eur(spent)} – auch der Vorfilter steht jetzt bis Mitternacht. "
                "Neue Kandidaten bleiben liegen.")
    if stage >= 1.0:
        return (f"🛑 Claude-Tageslimit erreicht: {_eur(spent)} von {_eur(limit)}. Der Chefredakteur pausiert bis "
                f"Mitternacht, bis {_eur(limit * costs.PREFILTER_HARD_FACTOR)} läuft nur noch der Vorfilter. "
                "Mehr Budget: im Terminal sagen, dann setze ich costs.extra_eur für heute.")
    icon = "⚠️" if stage >= 0.75 else "ℹ️"
    text = f"{icon} Claude-Budget heute zu {stage:.0%} verbraucht: {_eur(spent)} von {_eur(limit)}."
    if rate > 0:
        eta = now + timedelta(hours=(limit - spent) / rate)
        local = eta.astimezone(ZoneInfo(cfg.timezone))
        midnight = now.astimezone(ZoneInfo(cfg.timezone)).replace(hour=0, minute=0, second=0) + timedelta(days=1)
        text += (f" Bei {_eur(rate)}/h ist es gegen {local:%H:%M} Uhr leer." if local < midnight
                 else " Bei diesem Tempo reicht es bis Mitternacht.")
    return text


def due(conn: sqlite3.Connection, cfg: Config, now: datetime | None = None) -> list[str]:
    """Meldungen für neu erreichte Stufen; merkt sich die höchste gemeldete Stufe je Tag und Limit."""
    now = now or utcnow()
    spent, limit = costs.spent_today_eur(conn, cfg, now), costs.daily_limit(cfg, now)
    if limit <= 0:
        return []
    day = now.astimezone(ZoneInfo(cfg.timezone)).date().isoformat()
    key = f"{day}@{limit:.2f}"
    row = conn.execute("SELECT value FROM flags WHERE name = ?", (FLAG,)).fetchone()
    done = 0.0
    if row and row["value"].rsplit("|", 1)[0] == key:
        done = float(row["value"].rsplit("|", 1)[1])
    stages = sorted({*cfg.costs.warn_at, costs.PREFILTER_HARD_FACTOR})
    reached = [s for s in stages if spent >= limit * s and s > done]
    if not reached:
        return []
    top = reached[-1]  # mehrere Stufen auf einmal (z. B. nach Neustart): nur die höchste melden
    conn.execute("INSERT INTO flags (name, value, set_at, set_by) VALUES (?, ?, ?, 'costs') "
                 "ON CONFLICT(name) DO UPDATE SET value = excluded.value, set_at = excluded.set_at",
                 (FLAG, f"{key}|{top}", iso(now)))
    return [message(cfg, top, spent, limit, _rate_per_h(conn, now), now)]


def make_handlers(conn: sqlite3.Connection, cfg: Config, notify) -> dict[str, jobs.Handler]:
    async def handler(payload: dict) -> None:
        jobs.ensure_scheduled(conn, JOB, utcnow() + EVERY)
        for msg in due(conn, cfg):
            await notify(msg, [])

    return {JOB: handler}


def schedule(conn: sqlite3.Connection) -> None:
    jobs.ensure_scheduled(conn, JOB)
