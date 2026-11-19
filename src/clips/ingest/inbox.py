"""Eingangsordner für Kampagnen-Footage: data/inbox/kampagne-<id>/ (Dateien per Finder hineinlegen).

Jede neue Videodatei wird als Quelle angelegt, die Lautheit ausgewertet und die stärksten Momente
gehen als Kandidaten an die Redaktion. Für Footage gibt es weder Chat noch Zuschauer-Clips.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from clips.core import jobs
from clips.core.audit import audit
from clips.core.config import Config
from clips.core.db import iso, parse_iso, utcnow
from clips.ingest import local_file
from clips.signals import audio, fuse
from clips.signals.jobs import EDITOR_JOB

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".ts", ".m4v", ".webm"}
SCAN_JOB = "inbox.scan"
TRANSCRIPT_SCAN_JOB = "inbox.transcript_scan"
SETTLE_S = 60  # Datei erst nehmen, wenn sie eine Minute nicht mehr gewachsen ist
# Footage hat nur das Lautheitssignal; bei 1,5 blieben aus drei Stunden nur 5 Spitzen übrig.
# Die stärksten (bis max_candidates) gehen an die Redaktion, die aussortiert.
FOOTAGE_MIN_SCORE = 1.0
SHORT_FILE_S = 180  # Kampagnen-Replays (Kampagne 313: 50–120 s) haben keinen Vorlauf für die Spitzensuche


def root(cfg: Config) -> Path:
    return cfg.data_path / "inbox"


def footage_campaigns(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT p.*, c.title AS campaign_title FROM permissions p JOIN campaigns c ON c.id = p.campaign_id "
        "WHERE p.kind = 'campaign' AND p.revoked_at IS NULL AND p.ingest_modes LIKE '%local_file%' "
        "AND c.status IN ('joined','active')"
    ).fetchall()


def recorded_at_for(perm: sqlite3.Row, path: Path, index: int) -> datetime:
    """Zeitstempel innerhalb des erlaubten Fensters (bei reinem Datum: Tagesbeginn UTC)."""
    if perm["footage_from"]:
        start = parse_iso(perm["footage_from"]) + timedelta(hours=12)
        return start + timedelta(hours=6 * index)  # mehrere Dateien nicht übereinanderlegen
    return datetime.fromtimestamp(path.stat().st_mtime, UTC)


def analyze(conn: sqlite3.Connection, cfg: Config, stream_id: int, max_candidates: int = 30) -> list[int]:
    stream = conn.execute("SELECT * FROM streams WHERE id = ?", (stream_id,)).fetchone()
    audio.process_new_segments(conn, cfg, stream_id, Path(stream["buffer_dir"]), include_last=True)
    start = int(parse_iso(stream["started_at"]).timestamp())
    end = int(parse_iso(stream["ended_at"]).timestamp())
    if end - start <= SHORT_FILE_S:  # vorgeschnittenes Replay: ganze Datei an die Redaktion, sie wählt den Ausschnitt
        cid = add_candidate(conn, cfg, stream_id, start, (start + end) // 2, FOOTAGE_MIN_SCORE, {"kurze_datei": 1.0},
                            window=(start - (start + end) // 2, end - (start + end) // 2))
        return [cid] if cid else []
    _before, after = cfg.signals.window
    peaks = fuse.detect_range(conn, cfg, stream_id, start + cfg.signals.min_history_s, end - after,
                             min_score=FOOTAGE_MIN_SCORE)
    limit = max(3, min(max_candidates, (end - start) // 180))
    return [cid for p in peaks[:limit] if (cid := add_candidate(conn, cfg, stream_id, start, p.t, p.score, p.parts))]


def add_candidate(conn: sqlite3.Connection, cfg: Config, stream_id: int, stream_start: int, peak_t: int, score: float,
                  parts: dict, window: tuple[int, int] | None = None) -> int | None:
    """Kandidat um peak_t anlegen und an die Redaktion geben; None, wenn schon einer in der Nähe liegt."""
    if conn.execute("SELECT 1 FROM candidates WHERE stream_id = ? AND abs(peak_t - ?) < ?",
                    (stream_id, peak_t, cfg.signals.min_peak_gap_s)).fetchone():
        return None
    before, after = window or cfg.signals.window
    s0, e0 = max(peak_t + before, stream_start), peak_t + after
    ended = conn.execute("SELECT ended_at FROM streams WHERE id = ?", (stream_id,)).fetchone()
    if ended and ended[0]:  # kurze Dateien (z. B. 90-s-Replays): Fenster nicht über das Dateiende hinaus
        end = int(parse_iso(ended[0]).timestamp())
        if e0 > end:
            s0, e0 = max(stream_start, s0 - (e0 - end)), end
    cid = conn.execute(
        "INSERT INTO candidates (stream_id, t_start, t_end, wall_start, signals_json, fused_score, status, peak_t, "
        "created_at) VALUES (?,?,?,?,?,?,'new',?,?)",
        (stream_id, s0, e0, iso(datetime.fromtimestamp(s0, UTC)), json.dumps(parts, ensure_ascii=False),
         score, peak_t, iso(utcnow())),
    ).lastrowid
    jobs.enqueue(conn, EDITOR_JOB, {"candidate_id": cid})
    return cid


def scan(conn: sqlite3.Connection, cfg: Config) -> list[str]:
    """Gibt Meldungen für Andy zurück."""
    messages = []
    known = {r["title"] for r in conn.execute("SELECT title FROM streams WHERE ingest_mode = 'local_file'")}
    for perm in footage_campaigns(conn):
        folder = root(cfg) / f"kampagne-{perm['campaign_id']}"
        folder.mkdir(parents=True, exist_ok=True)
        if not perm["confirmed_by_owner_at"]:
            continue  # erst nach „Aktivieren“ verarbeiten
        files = sorted(p for p in folder.iterdir() if p.suffix.lower() in VIDEO_EXT and p.is_file())
        for i, f in enumerate(files):
            title = f"kampagne-{perm['campaign_id']}/{f.name}"
            if title in known or time.time() - f.stat().st_mtime < SETTLE_S:
                continue
            sid = local_file.register(conn, cfg, perm["streamer_id"], f, recorded_at_for(perm, f, i), title=title,
                                      game=f"Kampagne #{perm['campaign_id']}")
            conn.execute("UPDATE streams SET eligible_permission_id = ? WHERE id = ?", (perm["id"], sid))
            cands = analyze(conn, cfg, sid)
            jobs.enqueue(conn, TRANSCRIPT_SCAN_JOB, {"stream_id": sid})
            audit(conn, "ingest", "inbox.file", title, "registered", details={"candidates": len(cands)})
            messages.append(f"Footage für „{perm['campaign_title']}“ übernommen: {f.name} → {len(cands)} Kandidaten aus "
                            "der Lautheit, die Redaktion prüft sie jetzt. Der Transkript-Scan sucht weitere Momente.")
    return messages


def make_handlers(conn: sqlite3.Connection, cfg: Config, notify) -> dict[str, jobs.Handler]:
    async def handler(payload: dict) -> None:
        jobs.ensure_scheduled(conn, SCAN_JOB, utcnow() + timedelta(minutes=1))
        for msg in await asyncio.to_thread(scan, conn, cfg):
            await notify(msg, [])

    return {SCAN_JOB: handler}


def schedule(conn: sqlite3.Connection) -> None:
    jobs.ensure_scheduled(conn, SCAN_JOB)
