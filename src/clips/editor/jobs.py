"""Job-Handler der Redaktion: ein Job je Kandidat."""

from __future__ import annotations

import asyncio
import sqlite3
from datetime import date

import httpx

from clips.core import jobs
from clips.core.config import Config
from clips.editor import pipeline
from clips.editor.llm import LLM
from clips.signals.jobs import EDITOR_JOB


def make_handlers(conn: sqlite3.Connection, cfg: Config, notify, http: httpx.Client) -> dict[str, jobs.Handler]:
    state: dict = {"llm": None, "budget_warned_day": None}

    async def candidate(payload: dict) -> None:
        if state["llm"] is None:
            state["llm"] = LLM(conn, cfg)
        result = await asyncio.to_thread(pipeline.process, conn, cfg, int(payload["candidate_id"]), state["llm"], http)
        if result == "skipped_budget":
            if state["budget_warned_day"] != date.today():
                state["budget_warned_day"] = date.today()
                await notify(f"Tageslimit für Claude erreicht ({cfg.costs.daily_limit_eur:.2f} €): "
                             "Kandidaten werden heute nur noch vorgefiltert.", [])

    return {EDITOR_JOB: candidate}
