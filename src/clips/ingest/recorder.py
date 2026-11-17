"""Mitschnitt per streamlink in einen Ringpuffer aus 60-Sekunden-Segmenten (D2: nur Kampagnen-Streams).

Läuft nur, wenn `ingest.allow_recorder` an ist UND `rights.check` für den Stream den Modus
`recorder` erlaubt (nur Kampagnen-Erlaubnisse). Vor jedem Start wird erneut geprüft.
"""

from __future__ import annotations

import asyncio
import logging
import os
import shlex
import signal
import sqlite3
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path

from clips.core import flags, tools
from clips.core.audit import audit
from clips.core.config import Config
from clips.core.db import utcnow
from clips.discovery.prioritize import eligibility
from clips.discovery.run import watchlist
from clips.ingest.storage import INGEST_PAUSE

log = logging.getLogger(__name__)

Notify = Callable[[str, list[tuple[str, str]]], Awaitable[None]]
CommandBuilder = Callable[[sqlite3.Row, Path], str]
RESTART_BACKOFF_S = (5, 15, 30, 60, 120)


def stream_url(row: sqlite3.Row) -> str:
    if row["platform"] == "twitch":
        return f"https://www.twitch.tv/{row['login']}"
    if row["platform"] == "kick":
        return f"https://kick.com/{row['login']}"
    raise ValueError(f"kein Mitschnitt für Plattform {row['platform']} (YouTube wird nie heruntergeladen)")


def default_command(cfg: Config) -> CommandBuilder:
    def build(row: sqlite3.Row, out_dir: Path) -> str:
        sl = shlex.join([
            "streamlink", "--stdout", "--retry-open", "3", "--stream-segment-threads", "2",
            stream_url(row), cfg.tools.streamlink_quality,
        ])
        ff = shlex.join([
            tools.ffmpeg(cfg), "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-map", "0", "-c", "copy",
            "-f", "segment", "-segment_time", str(cfg.tools.segment_s), "-segment_atclocktime", "1",
            "-reset_timestamps", "1", "-strftime", "1", str(out_dir / "%Y%m%dT%H%M%SZ.ts"),
        ])
        return f"{sl} | {ff}"

    return build


def may_record(conn: sqlite3.Connection, cfg: Config, row: sqlite3.Row) -> bool:
    if not cfg.ingest.allow_recorder or row["platform"] == "youtube":
        return False
    best = eligibility(conn, row["streamer_id"], row["platform"], utcnow(), cfg.ingest.allow_recorder)
    return best is not None and best[1] == "recorder"


@dataclass
class Running:
    proc: asyncio.subprocess.Process
    out_dir: Path
    started: float
    restarts: list[float] = field(default_factory=list)


class Recorder:
    def __init__(self, cfg: Config, notify: Notify, command: CommandBuilder | None = None):
        self.cfg = cfg
        self.notify = notify
        self.command = command or default_command(cfg)
        self.running: dict[int, Running] = {}
        self._crashes: dict[int, list[float]] = {}

    def out_dir(self, row: sqlite3.Row) -> Path:
        return self.cfg.data_path / "buffer" / f"{row['platform']}-{row['login']}-{row['platform_stream_id']}"

    async def sync(self, conn: sqlite3.Connection) -> dict[str, int]:
        stats = {"running": 0, "started": 0, "stopped": 0}
        desired: dict[int, sqlite3.Row] = {}
        if self.cfg.ingest.allow_recorder and not flags.is_set(conn, INGEST_PAUSE):
            rows = [r for r in watchlist(conn, 50) if r["ingest_mode"] == "recorder" and may_record(conn, self.cfg, r)]
            kinds = {r["id"]: conn.execute("SELECT kind FROM permissions WHERE id = ?",
                                           (r["eligible_permission_id"],)).fetchone()["kind"] for r in rows}
            direct = [r for r in rows if kinds[r["id"]] != "campaign"]
            # Plätze für Streamer mit direkter Zusage (Gleis B, deutsche Streamer) freihalten, Rest nach Priorität
            for r in direct[: self.cfg.ingest.reserved_direct_slots]:
                desired[r["id"]] = r
            for r in rows:
                if len(desired) >= self.cfg.ingest.max_parallel:
                    break
                desired.setdefault(r["id"], r)
        for sid in list(self.running):
            if sid not in desired:
                await self._stop(conn, sid, "nicht mehr erlaubt oder beendet")
                stats["stopped"] += 1
        for sid, row in desired.items():
            run = self.running.get(sid)
            if run and run.proc.returncode is None:
                continue
            if run:  # Prozess ist abgestürzt
                self.running.pop(sid)
                if not self._may_restart(sid):
                    continue
            await self._start(conn, row)
            stats["started"] += 1
        stats["running"] = sum(1 for r in self.running.values() if r.proc.returncode is None)
        return stats

    def _may_restart(self, sid: int) -> bool:
        now = time.monotonic()
        crashes = [t for t in self._crashes.get(sid, []) if now - t < 600]
        wait = RESTART_BACKOFF_S[min(len(crashes), len(RESTART_BACKOFF_S) - 1)]
        if crashes and now - crashes[-1] < wait:
            self._crashes[sid] = crashes
            return False
        self._crashes[sid] = crashes + [now]
        return True

    async def _start(self, conn: sqlite3.Connection, row: sqlite3.Row) -> None:
        out_dir = self.out_dir(row)
        out_dir.mkdir(parents=True, exist_ok=True)
        log_dir = self.cfg.data_path / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        logf = open(log_dir / f"recorder-{row['id']}.log", "ab")
        proc = await asyncio.create_subprocess_shell(
            self.command(row, out_dir), stdout=logf, stderr=logf, start_new_session=True,
            env={**os.environ, "TZ": "UTC"},
        )
        logf.close()
        first = row["id"] not in self._crashes or len(self._crashes[row["id"]]) <= 1
        self.running[row["id"]] = Running(proc, out_dir, time.monotonic())
        conn.execute("UPDATE streams SET buffer_dir = ? WHERE id = ?", (str(out_dir), row["id"]))
        audit(conn, "ingest", "recorder.start", f"stream:{row['id']}", "start", details={"login": row["login"]})
        if first:
            await self.notify(f"Mitschnitt läuft: {row['display_name']} ({row['platform']})", [])

    async def _stop(self, conn: sqlite3.Connection, sid: int, reason: str) -> None:
        run = self.running.pop(sid)
        if run.proc.returncode is None:
            try:
                os.killpg(run.proc.pid, signal.SIGTERM)
                await asyncio.wait_for(run.proc.wait(), 10)
            except (ProcessLookupError, TimeoutError):
                try:
                    os.killpg(run.proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        audit(conn, "ingest", "recorder.stop", f"stream:{sid}", "stop", reason)

    async def stop_all(self, conn: sqlite3.Connection) -> None:
        for sid in list(self.running):
            await self._stop(conn, sid, "Pipeline beendet")
