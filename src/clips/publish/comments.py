"""Automatische Antworten auf Kommentare unter eigenen Posts (Andy, 18.11.): alle 10 Minuten über die Zernio-Inbox
(GET /v1/inbox/comments, GET/POST /v1/inbox/comments/{postId}; docs.zernio.com/products/comments). Haiku formuliert,
jede Antwort erscheint in Telegram. Kommentare der eigenen Konten, schon beantwortete und kritische (Spam, Hass,
Beleidigung, Streit) werden übersprungen. Nur eigene Posts – kein Liken/Kommentieren fremder Videos (Plattformregeln,
Kampagnen: „manipulated engagement“).
"""

from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
from datetime import timedelta

import httpx
from pydantic import BaseModel

from clips.core import jobs
from clips.core.config import ROOT, Config, secret
from clips.core.db import iso, utcnow
from clips.editor.llm import LLM, BudgetExceeded
from clips.publish.zernio import ZernioClient

log = logging.getLogger(__name__)
JOB = "comments.reply"
EVERY = timedelta(minutes=10)
MAX_PER_RUN = 20
MAX_PER_DAY = 150
PLATFORM_NAMES = {"tiktok": "TikTok", "instagram": "Instagram", "youtube": "YouTube"}


class Reply(BaseModel):
    antworten: bool
    text: str


SCHEMA = {"type": "object", "additionalProperties": False, "required": ["antworten", "text"],
          "properties": {"antworten": {"type": "boolean"}, "text": {"type": "string"}}}


def _comments(body: dict) -> list[dict]:
    return body.get("comments") or body.get("data") or []


def open_comments(conn: sqlite3.Connection, zc: ZernioClient) -> list[tuple[dict, dict]]:
    """(Post, Kommentar) für alle noch nicht bearbeiteten fremden Kommentare."""
    own_handles = {r[0].lower() for r in conn.execute("SELECT handle FROM accounts")}
    out = []
    for prof in zc.profiles():
        _, body = zc._req("GET", "/inbox/comments", params={"profileId": prof["_id"], "limit": 50})
        for post in body.get("data") or []:
            if not post.get("commentCount"):
                continue
            _, thread = zc._req("GET", f"/inbox/comments/{post['id']}", params={"accountId": post["accountId"]})
            for c in _comments(thread):
                who = c.get("from") or {}
                name = (who.get("username") or who.get("name") or "").lstrip("@").lower()
                if who.get("isOwner") or name in own_handles or not c.get("canReply", True):
                    continue
                if any((r.get("from") or {}).get("isOwner")
                       or ((r.get("from") or {}).get("username") or (r.get("from") or {}).get("name") or "")
                       .lstrip("@").lower() in own_handles for r in c.get("replies") or []):
                    continue  # schon von uns beantwortet (z. B. von Hand)
                if conn.execute("SELECT 1 FROM comment_replies WHERE comment_id = ?", (c["id"],)).fetchone():
                    continue
                out.append((post, c))
    return out


def replies_today(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM comment_replies WHERE status = 'replied' AND created_at >= ?",
                        (iso(utcnow() - timedelta(days=1)),)).fetchone()[0]


async def run(conn: sqlite3.Connection, cfg: Config, zc: ZernioClient, llm: LLM, notify) -> int:
    lang_of = {r["zernio_account_id"]: r["language"] for r in conn.execute("SELECT * FROM accounts")}
    done = 0
    for post, c in (await asyncio.to_thread(open_comments, conn, zc))[:MAX_PER_RUN]:
        if replies_today(conn) >= MAX_PER_DAY:
            break
        text = (c.get("message") or c.get("text") or "").strip()
        lang = lang_of.get(post["accountId"], "en")
        out = llm.structured(model=cfg.editor.prefilter_model, purpose="comments",
                             system=(ROOT / "prompts" / "comment_reply.md").read_text(encoding="utf-8"),
                             schema=SCHEMA, out=Reply, effort="low", max_tokens=400,
                             content=[{"type": "text", "text": json.dumps(
                                 {"sprache_konto": lang, "plattform": post.get("platform"),
                                  "post": (post.get("content") or "")[:300], "kommentar": text[:500]},
                                 ensure_ascii=False)}])
        status, reply = "skipped", ""
        if out and out.antworten and out.text.strip():
            reply = out.text.strip()[:300]
            try:
                zc._req("POST", f"/inbox/comments/{post['id']}",
                        json={"accountId": post["accountId"], "commentId": c["id"], "message": reply})
                status = "replied"
            except Exception as exc:
                status, reply = "failed", f"{reply} [{exc}]"[:400]
        conn.execute("INSERT OR REPLACE INTO comment_replies (comment_id, post_id, platform, account_id, comment, reply, "
                     "status, created_at) VALUES (?,?,?,?,?,?,?,?)",
                     (c["id"], post["id"], post.get("platform"), post["accountId"], text[:500], reply, status, iso(utcnow())))
        if status == "replied":
            done += 1
            where = f"{PLATFORM_NAMES.get(post.get('platform'), post.get('platform'))} {lang.upper()}"
            await notify(f"💬 Kommentar beantwortet auf {where}\n„{text[:200]}“\n→ „{reply}“", [])
    return done


def make_handlers(conn: sqlite3.Connection, cfg: Config, notify, http: httpx.Client) -> dict[str, jobs.Handler]:
    state: dict = {"llm": None}

    async def handler(payload: dict) -> None:
        jobs.ensure_scheduled(conn, JOB, utcnow() + EVERY)
        if not cfg.publish.live or not secret("ZERNIO_API_KEY"):
            return
        state["llm"] = state["llm"] or LLM(conn, cfg)
        try:
            await run(conn, cfg, ZernioClient(secret("ZERNIO_API_KEY"), http), state["llm"], notify)
        except BudgetExceeded:
            return
        except Exception as exc:
            log.warning("Kommentar-Antworten: %s", exc)

    return {JOB: handler}


def schedule(conn: sqlite3.Connection) -> None:
    jobs.ensure_scheduled(conn, JOB, utcnow() + timedelta(minutes=2))
