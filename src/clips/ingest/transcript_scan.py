"""Transkript-Scan für Footage: das ganze Video in 10-Minuten-Stücken transkribieren, ein günstiges Modell markiert
die Momente, die als Kurzclip taugen, und daraus werden Kandidaten.

Footage hat weder Chat noch Zuschauer-Clips, und bei lauten Streamern trifft die Lautheit vor allem Gerede
(Kampagne 14: alle 30 Lautheits-Kandidaten abgelehnt). Kosten für drei Stunden: Groq ca. 0,12 $, Haiku wenige Cent.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from pydantic import Field

from clips.core import jobs
from clips.core.audit import audit
from clips.core.config import Config
from clips.core.db import parse_iso, utcnow
from clips.editor.llm import LLM, BudgetExceeded
from clips.editor.pipeline import PROMPTS
from clips.editor.schema import _M, _obj
from clips.ingest import media
from clips.ingest.inbox import TRANSCRIPT_SCAN_JOB, add_candidate
from clips.signals import asr

CHUNK_S = 600  # 10 min 16-kHz-Mono-WAV ≈ 19 MB, unter Groqs 25-MB-Grenze
LINE_S = 6.0
MIN_SCORE = 60
# Die Sekunde ist nur zeilengenau (6 s): Fenster mittig um den Moment, damit die Pointe nicht abgeschnitten wird
WINDOW = (-25, 25)


class Moment(_M):
    sekunde: float
    score: int = Field(ge=0, le=100)
    grund: str = Field(max_length=300)


class Scan(_M):
    momente: list[Moment] = Field(max_length=8)


SCAN_SCHEMA = _obj({"momente": {"type": "array", "items": _obj(
    {"sekunde": {"type": "number"}, "score": {"type": "integer"}, "grund": {"type": "string"}})}})


def lines(words: list[dict]) -> list[str]:
    """Wörter zu Zeilen von höchstens LINE_S Sekunden: „[12] text“."""
    out: list[str] = []
    cur: list[str] = []
    t0 = None
    for w in words:
        if t0 is None:
            t0 = w["s"]
        elif w["s"] - t0 >= LINE_S:
            out.append(f"[{int(t0)}] {' '.join(cur)}")
            cur, t0 = [], w["s"]
        cur.append(w["w"])
    if cur:
        out.append(f"[{int(t0)}] {' '.join(cur)}")
    return out


def _brief(conn: sqlite3.Connection, stream: sqlite3.Row) -> str | None:
    row = conn.execute(
        "SELECT c.title, c.rules_json FROM permissions p JOIN campaigns c ON c.id = p.campaign_id WHERE p.id = ?",
        (stream["eligible_permission_id"],)).fetchone()
    if row is None:
        return None
    return f"{row['title']}: {json.loads(row['rules_json'] or '{}').get('zusammenfassung', '')}".strip()


def scan(conn: sqlite3.Connection, cfg: Config, llm: LLM, stream_id: int, http: httpx.Client,
         max_candidates: int = 30) -> list[int]:
    stream = conn.execute("SELECT * FROM streams WHERE id = ?", (stream_id,)).fetchone()
    streamer = conn.execute("SELECT * FROM streamers WHERE id = ?", (stream["streamer_id"],)).fetchone()
    lang = streamer["language"] if streamer["language"] in ("de", "en") else None
    start = int(parse_iso(stream["started_at"]).timestamp())
    end = int(parse_iso(stream["ended_at"]).timestamp())
    buffer = Path(stream["buffer_dir"])
    work = cfg.data_path / "work" / "scan"
    brief = _brief(conn, stream)
    found: list[tuple[int, Moment]] = []
    for t in range(start, end, CHUNK_S):
        t1 = min(t + CHUNK_S, end)
        wav = media.extract_audio(cfg, buffer, datetime.fromtimestamp(t, UTC), datetime.fromtimestamp(t1, UTC),
                                  work / f"{stream_id}-{t}.wav")
        try:
            transcript = asr.transcribe(conn, cfg, wav, lang, t1 - t, http)
        finally:
            wav.unlink(missing_ok=True)
        if not transcript or not transcript["words"]:
            continue
        result = llm.structured(
            model=cfg.editor.prefilter_model, purpose="prefilter", system=(PROMPTS / "transcript_scan.md").read_text(),
            schema=SCAN_SCHEMA, out=Scan, effort="low", max_tokens=2000,
            content=[{"type": "text", "text": json.dumps({
                "streamer": streamer["display_name"], "sprache_original": lang, "kampagne": brief,
                "transkript": lines(transcript["words"])}, ensure_ascii=False)}],
        )
        found += [(t + int(m.sekunde), m) for m in (result.momente if result else [])
                  if m.score >= MIN_SCORE and 0 <= m.sekunde <= t1 - t]
    found.sort(key=lambda x: -x[1].score)
    created = []
    for peak, m in found:
        if len(created) >= max_candidates:
            break
        if cid := add_candidate(conn, cfg, stream_id, start, peak, m.score / 50,
                                {"transkript_scan": m.score, "grund": m.grund}, WINDOW):
            created.append(cid)
    audit(conn, "ingest", "inbox.transcript_scan", str(stream_id), "scanned",
          details={"momente": len(found), "kandidaten": len(created)})
    return created


def make_handlers(conn: sqlite3.Connection, cfg: Config, notify, http: httpx.Client) -> dict[str, jobs.Handler]:
    state: dict = {"llm": None}

    async def handler(payload: dict) -> None:
        if state["llm"] is None:
            state["llm"] = LLM(conn, cfg)
        try:
            cands = await asyncio.to_thread(scan, conn, cfg, state["llm"], int(payload["stream_id"]), http)
        except BudgetExceeded:
            # schon gefundene Kandidaten bleiben, ein neuer Lauf überspringt sie (add_candidate)
            jobs.enqueue(conn, TRANSCRIPT_SCAN_JOB, payload, run_at=utcnow() + timedelta(hours=6))
            await notify("Transkript-Scan pausiert: Tageslimit erreicht, in 6 Stunden geht es weiter.", [])
            return
        await notify(f"Transkript-Scan fertig: {len(cands)} weitere Kandidaten, die Redaktion prüft sie jetzt.", [])

    return {TRANSCRIPT_SCAN_JOB: handler}
