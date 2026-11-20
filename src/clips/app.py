"""Hauptprozess: Telegram-Bot und Job-Worker in einer asyncio-Schleife."""

from __future__ import annotations

import asyncio
import logging
import signal
from pathlib import Path

import httpx

from clips.campaigns import jobs as campaign_jobs
from clips.campaigns import monitor
from clips.core import budget_watch, jobs, maintenance, reminders, status
from clips.discovery import run as discovery
from clips.discovery.twitch import TwitchClient
from clips.editor import jobs as editor_jobs
from clips.gate import jobs as gate_jobs
from clips.publish import comments
from clips.publish import jobs as publish_jobs
from clips.carousel import publish as carousel_publish
from clips.carousel import review as carousel_review
from clips.ingest import inbox, transcript_scan, vod_backfill, youtube_watch
from clips.ingest import jobs as ingest_jobs
from clips.ingest.recorder import Recorder
from clips.radar import run as radar
from clips.rights import public_policy
from clips.render import jobs as render_jobs
from clips.signals import jobs as signal_jobs
from clips.signals.chat import ChatCounter, TwitchChat
from clips.core.config import Config, secret
from clips.core.db import open_db
from clips.core.telegram import build_app, notify, notify_html, send_video, video_meta

log = logging.getLogger(__name__)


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

        async def send(text: str, buttons: list[tuple[str, str]]) -> None:
            await notify(tg, chat_id, text, buttons)

        async def carousel_to_review(carousel_id: int) -> None:
            await carousel_review.send(conn, token, chat_id, carousel_id)

        async def html_msg(text: str, buttons: list[tuple[str, str]]) -> None:
            await notify_html(tg, chat_id, text, buttons)

        async def video(path, caption: str, buttons: list[tuple[str, str]]) -> None:
            meta = await asyncio.to_thread(video_meta, cfg, Path(path))
            await send_video(tg, chat_id, path, caption, buttons, meta)

        http = httpx.Client(timeout=30)
        recorder = Recorder(cfg, send)
        counter = ChatCounter()
        chat = TwitchChat(counter)
        twitch = None
        if secret("TWITCH_CLIENT_ID") and secret("TWITCH_CLIENT_SECRET"):
            twitch = TwitchClient(secret("TWITCH_CLIENT_ID"), secret("TWITCH_CLIENT_SECRET"), http)
        handlers: dict[str, jobs.Handler] = {
            monitor.JOB_KIND: monitor.make_handler(conn, send),
            **campaign_jobs.make_handlers(conn, cfg, send),
            **discovery.make_handlers(conn, cfg, send, http, html_msg),
            **ingest_jobs.make_handlers(conn, cfg, send, recorder),
            **signal_jobs.make_handlers(conn, cfg, chat, counter, twitch),
            **editor_jobs.make_handlers(conn, cfg, send, http),
            **render_jobs.make_handlers(conn, cfg),
            **gate_jobs.make_handlers(conn, cfg, video, send),
            **publish_jobs.make_handlers(conn, cfg, send, http, html_msg),
            **maintenance.make_handlers(conn, cfg),
            **inbox.make_handlers(conn, cfg, send),
            **transcript_scan.make_handlers(conn, cfg, send, http),
            **carousel_publish.make_handlers(conn, cfg, send, http),
            **public_policy.make_handlers(conn, cfg, send, http),
            **radar.make_handlers(conn, cfg, send, http, carousel_to_review),
            **reminders.make_handlers(send),
            **budget_watch.make_handlers(conn, cfg, send),
            **comments.make_handlers(conn, cfg, send, http),
            **status.make_report_handlers(conn, cfg, send),
            **youtube_watch.make_handlers(conn, cfg, send, http),
            **vod_backfill.make_handlers(conn, cfg, send, twitch),
        }
        jobs.ensure_scheduled(conn, monitor.JOB_KIND)
        discovery.schedule(conn, cfg)
        ingest_jobs.schedule(conn)
        signal_jobs.schedule(conn)
        maintenance.schedule(conn, cfg)
        inbox.schedule(conn)
        public_policy.schedule(conn)
        transcript_scan.schedule(conn)
        comments.schedule(conn)
        status.schedule_report(conn)
        budget_watch.schedule(conn)
        youtube_watch.schedule(conn)
        vod_backfill.schedule(conn)
        radar.schedule(conn, cfg)
        jobs.recover_running(conn)
        heavy = frozenset(cfg.jobs.heavy_kinds)
        workers = [
            asyncio.create_task(jobs.worker(
                conn, handlers, cfg.jobs.poll_interval_s, cfg.jobs.max_attempts, cfg.jobs.backoff_base_s, stop_event,
                timeout_s=cfg.jobs.timeout_s, recover=False, **lane,
            ))
            for lane in ({"kinds": heavy}, {"exclude": heavy})
        ]
        await stop_event.wait()
        log.info("stopping")
        await asyncio.gather(*workers)
        await chat.stop()
        counter.flush(conn)
        await recorder.stop_all(conn)
        http.close()
        await tg.updater.stop()
        await tg.stop()
    conn.close()
