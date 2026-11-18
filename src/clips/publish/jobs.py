"""Job-Handler des Publishers: planen, senden, Link nachholen, an Einreichung erinnern."""

from __future__ import annotations

import sqlite3

import httpx

from clips.core import jobs
from clips.core.config import Config, secret
from clips.core.kinds import PUBLISH_JOB
from clips.publish import publisher
from clips.publish.zernio import ZernioClient


def make_handlers(conn: sqlite3.Connection, cfg: Config, notify, http: httpx.Client,
                  notify_html=None) -> dict[str, jobs.Handler]:
    def client() -> ZernioClient:
        key = secret("ZERNIO_API_KEY")
        if not key:
            raise RuntimeError("ZERNIO_API_KEY fehlt in .env")
        return ZernioClient(key, http)

    async def plan(payload: dict) -> None:
        ids = publisher.plan(conn, cfg, int(payload["clip_id"]))
        if not ids:
            await notify(f"Clip #{payload['clip_id']}: kein passendes Konto verbunden – nichts geplant.", [])

    async def send(payload: dict) -> None:
        await publisher.send(conn, cfg, client(), int(payload["post_id"]), notify, notify_html)

    async def resolve(payload: dict) -> None:
        await publisher.resolve(conn, cfg, client(), int(payload["post_id"]), int(payload.get("attempt", 1)), notify,
                                notify_html)

    async def remind(payload: dict) -> None:
        await publisher.remind(conn, int(payload["submission_id"]), notify, notify_html)

    return {PUBLISH_JOB: plan, publisher.SEND_JOB: send, publisher.RESOLVE_JOB: resolve, publisher.REMIND_JOB: remind}
