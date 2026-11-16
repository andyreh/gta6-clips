"""Twitch-Chat lesend über IRC (offizielle Chat-Schnittstelle, anonymer Lesezugang „justinfan“).

Zählt pro Sekunde Nachrichten und „Hype“-Nachrichten (Lacher, Emotes, „clip“) und schreibt sie
gebündelt in `signal_seconds`. Kick-Chat gibt es offiziell nur per Webhook (öffentliche Adresse nötig)
und ist im MVP nicht dabei.
"""

from __future__ import annotations

import asyncio
import logging
import random
import re
import sqlite3
import ssl
import time
from collections import defaultdict

log = logging.getLogger(__name__)

HOST, PORT = "irc.chat.twitch.tv", 6697
HYPE = re.compile(
    r"\b(lul|kekw|omegalul|lmao+|lmfao|lol+|xd+|haha\w*|hahah\w*|pog\w*|w+|clip(\s*it)?|!clip|omg|wtf|"
    r"letsgo+|ez|sheesh|kappa|monkas\w*|pepelaugh|aware|krass|digga|alter|geil|junge|brudi|heftig)\b",
    re.I,
)
PRIVMSG = re.compile(r"^(?:@\S+ )?:\S+ PRIVMSG #(\w+) :(.*)$")


def is_hype(text: str) -> bool:
    return bool(HYPE.search(text)) or text.isupper() and len(text) >= 4


class ChatCounter:
    """Sammelt Zählerstände je (stream_id, Sekunde) und schreibt sie gebündelt."""

    def __init__(self):
        self.counts: dict[tuple[int, int], list[int]] = defaultdict(lambda: [0, 0])

    def add(self, stream_id: int, text: str, t: float | None = None) -> None:
        c = self.counts[(stream_id, int(t if t is not None else time.time()))]
        c[0] += 1
        c[1] += is_hype(text)

    def flush(self, conn: sqlite3.Connection) -> int:
        items, self.counts = self.counts, defaultdict(lambda: [0, 0])
        conn.executemany(
            "INSERT INTO signal_seconds (stream_id, t, chat, chat_hype) VALUES (?,?,?,?) "
            "ON CONFLICT(stream_id, t) DO UPDATE SET chat = COALESCE(chat, 0) + excluded.chat, "
            "chat_hype = COALESCE(chat_hype, 0) + excluded.chat_hype",
            [(sid, t, n, h) for (sid, t), (n, h) in items.items()],
        )
        return len(items)


class TwitchChat:
    """Eine IRC-Verbindung für alle beobachteten Kanäle; `set_channels` gleicht ab."""

    def __init__(self, counter: ChatCounter):
        self.counter = counter
        self.channels: dict[str, int] = {}  # login → stream_id
        self._writer: asyncio.StreamWriter | None = None
        self._task: asyncio.Task | None = None

    async def set_channels(self, wanted: dict[str, int]) -> None:
        old = set(self.channels)
        self.channels = dict(wanted)
        if self._writer is None:
            return
        for login in old - set(wanted):
            self._send(f"PART #{login}")
        for login in set(wanted) - old:
            self._send(f"JOIN #{login}")

    def _send(self, line: str) -> None:
        if self._writer:
            self._writer.write((line + "\r\n").encode())

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run(self) -> None:
        delay = 2
        while True:
            try:
                reader, self._writer = await asyncio.open_connection(HOST, PORT, ssl=ssl.create_default_context())
                self._send(f"NICK justinfan{random.randint(10000, 99999)}")
                for login in self.channels:
                    self._send(f"JOIN #{login}")
                delay = 2
                while line := await reader.readline():
                    msg = line.decode(errors="ignore").rstrip("\r\n")
                    if msg.startswith("PING"):
                        self._send("PONG" + msg[4:])
                        continue
                    if m := PRIVMSG.match(msg):
                        sid = self.channels.get(m.group(1).lower())
                        if sid is not None:
                            self.counter.add(sid, m.group(2))
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.warning("chat_reconnect", extra={"error": str(exc)})
            finally:
                if self._writer:
                    self._writer.close()
                self._writer = None
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)
