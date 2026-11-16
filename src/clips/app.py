"""Hauptprozess: Telegram-Bot und Job-Worker in einer asyncio-Schleife."""

from __future__ import annotations

import asyncio
import logging
import signal

from clips.core import jobs
from clips.core.config import Config, secret
from clips.core.db import open_db
from clips.core.telegram import build_app, notify

log = logging.getLogger(__name__)

# Job-Handler werden von den Modulen M2 ff. hier registriert.
HANDLERS: dict[str, jobs.Handler] = {}


async def run(cfg: Config) -> None:
    conn = open_db(cfg.db_path)
    token, chat = secret("TELEGRAM_BOT_TOKEN"), secret("TELEGRAM_CHAT_ID")
    if not token or not chat:
        raise SystemExit("TELEGRAM_BOT_TOKEN und TELEGRAM_CHAT_ID fehlen in .env")
    chat_id = int(chat)

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop_event.set)

    tg = build_app(cfg, conn, token, chat_id)
    async with tg:
        await tg.start()
        await tg.updater.start_polling(drop_pending_updates=True)
        await notify(tg, chat_id, "Pipeline gestartet. /status für den Zustand.")
        log.info("started")
        worker = asyncio.create_task(
            jobs.worker(
                conn, HANDLERS, cfg.jobs.poll_interval_s, cfg.jobs.max_attempts,
                cfg.jobs.backoff_base_s, stop_event,
            )
        )
        await stop_event.wait()
        log.info("stopping")
        await worker
        await tg.updater.stop()
        await tg.stop()
    conn.close()
