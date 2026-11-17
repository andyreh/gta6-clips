"""Job: Kampagnenregeln auslesen → Erlaubnis-Entwürfe → Zusammenfassung mit „Aktivieren“ an Telegram."""

from __future__ import annotations

import asyncio
import sqlite3

from clips.campaigns import extract
from clips.core import jobs
from clips.core.config import Config
from clips.editor.llm import LLM, BudgetExceeded

EXTRACT_JOB = "campaigns.extract"


def run_extract(conn: sqlite3.Connection, cfg: Config, llm: LLM, campaign_id: int) -> tuple[str, list[tuple[str, str]]]:
    try:
        rules, det = extract.read_rules(conn, cfg, llm, campaign_id)
    except BudgetExceeded:
        return "Tageslimit für Claude erreicht – Regeln morgen auslesen oder im Terminal: ./clips campaigns join " \
               f"{campaign_id}", []
    if rules is None:
        return f"Kampagne #{campaign_id}: Regeln konnten nicht gelesen werden. Bitte Briefing als Text hier schicken.", []
    drafts, questions = extract.apply(conn, cfg, campaign_id, rules, det)
    extract.set_awaiting(conn, campaign_id if questions else None)
    text = extract.summary(conn, campaign_id, rules, det, drafts, questions)
    buttons = [("Aktivieren", f"activate:camp:{campaign_id}"), ("Verwerfen", f"discard:camp:{campaign_id}")] if drafts else []
    return text, buttons


def make_handlers(conn: sqlite3.Connection, cfg: Config, notify) -> dict[str, jobs.Handler]:
    state: dict = {"llm": None}

    async def handler(payload: dict) -> None:
        if state["llm"] is None:
            state["llm"] = LLM(conn, cfg)
        text, buttons = await asyncio.to_thread(run_extract, conn, cfg, state["llm"], int(payload["campaign_id"]))
        await notify(text, buttons)

    return {EXTRACT_JOB: handler}
