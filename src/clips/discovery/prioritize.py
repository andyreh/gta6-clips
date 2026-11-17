"""Abgleich Live-Streams ↔ Rechte-Register und Priorisierung (Zuschauer × Vergütung × Frische)."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from clips.discovery import LiveStream
from clips.rights.registry import check
from clips.rights.rules import KIND_PRIORITY, LANGUAGES, TARGET_PLATFORMS, Decision

INGEST_ORDER = ("recorder", "official")  # Mitschnitt zuerst: liefert Ton-Signal und lückenlosen Puffer


def eligibility(
    conn: sqlite3.Connection, streamer_id: int, platform: str, now: datetime, allow_recorder: bool
) -> tuple[Decision, str] | None:
    """Beste gültige Erlaubnis für einen jetzt laufenden Stream (irgendeine Zielplattform/Sprache)."""
    best: tuple[Decision, str] | None = None
    for mode in INGEST_ORDER:
        for target in TARGET_PLATFORMS:
            for lang in LANGUAGES:
                d = check(conn, streamer_id, platform, target, lang, now, mode,
                          allow_recorder=allow_recorder, now=now, log=False)
                if not d.allowed:
                    continue
                rank = (KIND_PRIORITY[d.rules.kind], INGEST_ORDER.index(mode))
                if best is None or rank < (KIND_PRIORITY[best[0].rules.kind], INGEST_ORDER.index(best[1])):
                    best = (d, mode)
    return best


def pay_factor(conn: sqlite3.Connection, decision: Decision) -> float:
    """Kampagnen zählen mehr als unbezahlte Erlaubnisse: 1 + Satz je 1.000 Views."""
    if decision.rules and decision.rules.campaign_id:
        row = conn.execute("SELECT rate_per_1k_usd FROM campaigns WHERE id = ?", (decision.rules.campaign_id,)).fetchone()
        rate = row["rate_per_1k_usd"] if row and row["rate_per_1k_usd"] is not None else 1.0
        return 1.0 + rate
    return 1.0


def freshness(started_at: datetime, now: datetime) -> float:
    hours = max(0.0, (now - started_at).total_seconds() / 3600)
    return 1.0 / (1.0 + hours / 12)


def priority(stream: LiveStream, factor: float, now: datetime) -> float:
    return round(stream.viewer_count * factor * freshness(stream.started_at, now), 2)
