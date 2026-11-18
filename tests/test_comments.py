"""Automatische Antworten auf Kommentare unter eigenen Posts."""

import json

import httpx

from clips.core.db import iso, utcnow
from clips.editor.llm import LLM
from clips.publish import comments
from clips.publish.zernio import ZernioClient

from test_editor import FakeClient


def _zernio(sent):
    def handler(req: httpx.Request):
        p = req.url.path
        if p.endswith("/profiles"):
            return httpx.Response(200, json={"profiles": [{"_id": "prof1", "name": "Default"}]})
        if p.endswith("/inbox/comments"):
            return httpx.Response(200, json={"data": [
                {"id": "yt1", "platform": "youtube", "accountId": "zyt", "content": "Tomo clip", "commentCount": 3}]})
        if p.endswith("/inbox/comments/yt1") and req.method == "GET":
            return httpx.Response(200, json={"comments": [
                {"id": "c1", "message": "this is gta 6? looks trash", "from": {"name": "@fan"}, "canReply": True},
                {"id": "c2", "message": "hype!", "from": {"username": "leonida.clips.de"}, "canReply": True},
                {"id": "c3", "message": "lol", "from": {"name": "@x"}, "canReply": True,
                 "replies": [{"from": {"isOwner": True}}]}]})
        if p.endswith("/inbox/comments/yt1") and req.method == "POST":
            sent.append(json.loads(req.content))
            return httpx.Response(200, json={"success": True})
        return httpx.Response(404, json={})
    return ZernioClient("sk", httpx.Client(transport=httpx.MockTransport(handler)))


async def test_replies_only_to_new_foreign_comments(conn, cfg):
    for h, lang, zid in (("leonida.clips.96", "en", "zyt"), ("leonida.clips.de", "de", "zigde")):
        conn.execute("INSERT INTO accounts (platform, handle, language, zernio_account_id, status, warmup_started_at) "
                     "VALUES ('youtube', ?, ?, ?, 'active', ?)", (h, lang, zid, iso(utcnow())))
    sent, msgs = [], []

    async def notify(text, buttons):
        msgs.append(text)

    llm = LLM(conn, cfg, FakeClient([{"antworten": True, "text": "It's early days 😄 which moment should we clip next?"}]))
    assert await comments.run(conn, cfg, _zernio(sent), llm, notify) == 1
    assert sent == [{"accountId": "zyt", "commentId": "c1", "message": "It's early days 😄 which moment should we clip next?"}]
    assert "YouTube EN" in msgs[0] and "looks trash" in msgs[0]
    assert await comments.run(conn, cfg, _zernio(sent), LLM(conn, cfg, FakeClient([])), notify) == 0  # nicht doppelt
