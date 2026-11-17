"""Outreach-Liste (Gleis B): deutschsprachige GTA-6-Kanäle mit 300–5.000 Zuschauern, nicht im Register.

Nur Liste und Vorlage – der Versand bleibt manuell (R2: keine Massen-DMs).
"""

from __future__ import annotations

import csv
import sqlite3
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from clips.core.config import Config
from clips.core.db import iso, utcnow
from clips.discovery import LiveStream

TEMPLATE = """Betreff: Kostenlose GTA-6-Clips von deinen Streams – darf ich?

Hi {name}, ich baue gerade einen deutschen Kanal für GTA-6-Highlights (TikTok, Shorts, Reels) und würde gern die besten Momente aus deinen Streams als Kurzclips posten – immer mit deinem Namen im Bild und Link zu deinem Kanal, kostenlos für dich.
Was ich brauche: ein kurzes „Ja“ von dir als Antwort auf diese Nachricht. Damit ich nur die offiziellen Twitch-Clip-Funktionen nutze, trag mich bitte zusätzlich als Editor ein (Creator-Dashboard → Einstellungen → Rollenverwaltung → Rolle hinzufügen → Editor: <dein Twitch-Name>). Das kannst du jederzeit wieder entfernen.
Regeln, an die ich mich halte: keine Story-Spoiler, keine Cutscenes, nichts, was dich schlecht dastehen lässt; du kannst jeden Clip löschen lassen und die Erlaubnis jederzeit widerrufen.
Passt das für dich? Gern auch mit Einschränkungen (nur bestimmte Plattformen, nur bestimmte Streams).
Viele Grüße, Andy · <Impressum-Link>
"""

EXPORT_JOB = "outreach.export"


def channel_url(platform: str, login: str) -> str:
    return f"https://www.twitch.tv/{login}" if platform == "twitch" else f"https://kick.com/{login}"


def record_candidates(conn: sqlite3.Connection, cfg: Config, streams: list[LiveStream]) -> int:
    o = cfg.discovery.outreach
    now = iso(utcnow())
    n = 0
    for s in streams:
        if (s.language or "").lower() not in o.languages or not (o.min_viewers <= s.viewer_count <= o.max_viewers):
            continue
        known = conn.execute(
            "SELECT 1 FROM streamers WHERE platform = ? AND lower(login) = ?", (s.platform, s.login)
        ).fetchone()
        if known:
            continue
        conn.execute(
            "INSERT INTO outreach_candidates (platform, login, display_name, platform_user_id, language, max_viewers, "
            "last_title, first_seen_at, last_seen_at) VALUES (?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(platform, login) DO UPDATE SET max_viewers = MAX(max_viewers, excluded.max_viewers), "
            "last_title = excluded.last_title, last_seen_at = excluded.last_seen_at",
            (s.platform, s.login, s.display_name, s.user_id, s.language, s.viewer_count, s.title[:200], now, now),
        )
        n += 1
    return n


def export(conn: sqlite3.Connection, cfg: Config, today: datetime | None = None) -> tuple[Path | None, list[sqlite3.Row]]:
    """Schreibt alle noch nicht exportierten Kandidaten als CSV, dazu einmalig die Vorlage."""
    rows = conn.execute(
        "SELECT * FROM outreach_candidates WHERE exported_at IS NULL "
        "AND NOT EXISTS (SELECT 1 FROM streamers s WHERE s.platform = outreach_candidates.platform "
        "AND lower(s.login) = outreach_candidates.login) ORDER BY max_viewers DESC"
    ).fetchall()
    if not rows:
        return None, []
    out_dir = cfg.data_path / "outreach"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = (today or utcnow()).astimezone(ZoneInfo(cfg.timezone)).strftime("%Y-%m-%d")
    path = out_dir / f"outreach-{stamp}.csv"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["plattform", "kanal", "link", "max_zuschauer", "sprache", "letzter_titel", "anschreiben"])
        for r in rows:
            w.writerow([r["platform"], r["display_name"], channel_url(r["platform"], r["login"]), r["max_viewers"],
                        r["language"], r["last_title"], TEMPLATE.format(name=r["display_name"]).splitlines()[2]])
    (out_dir / "ANSCHREIBEN.txt").write_text(TEMPLATE.format(name="<Name>"), encoding="utf-8")
    conn.executemany("UPDATE outreach_candidates SET exported_at = ? WHERE id = ?",
                     [(iso(utcnow()), r["id"]) for r in rows])
    return path, rows


def summary(path: Path, rows: list[sqlite3.Row], limit: int = 15) -> str:
    lines = [f"Outreach-Liste: {len(rows)} neue deutsche GTA-Kanäle (GTA 6 und GTA V, 300–5.000 Zuschauer).", f"Datei: {path}"]
    for r in rows[:limit]:
        lines.append(f"• {r['display_name']} ({r['max_viewers']}) {channel_url(r['platform'], r['login'])}")
    lines.append("Vorlage: data/outreach/ANSCHREIBEN.txt – bitte selbst verschicken, Antworten als Screenshot sichern.")
    return "\n".join(lines)


def next_run(cfg: Config, now: datetime | None = None) -> datetime:
    tz = ZoneInfo(cfg.timezone)
    local = (now or utcnow()).astimezone(tz)
    target = datetime.combine(local.date(), time(cfg.discovery.outreach.report_hour), tz)
    return target if target > local else target + timedelta(days=1)
