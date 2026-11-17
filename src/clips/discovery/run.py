"""Discovery-Zyklus (alle 2 Minuten): Live-Streams holen, mit dem Register abgleichen,
priorisieren, Outreach-Kandidaten sammeln. Ergebnis: `streams`-Tabelle + `watchlist()`."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import httpx

from clips.core import jobs
from clips.core.audit import audit
from clips.core.config import Config, secret
from clips.core.db import iso, utcnow
from clips.discovery import LiveStream, outreach
from clips.discovery.kick import KickClient
from clips.discovery.prioritize import eligibility, pay_factor, priority
from clips.discovery.twitch import TwitchClient

log = logging.getLogger(__name__)

JOB_KIND = "discovery.poll"
Notify = Callable[[str, list[tuple[str, str]]], Awaitable[None]]


@dataclass
class Fetched:
    register: dict[str, list[LiveStream]] = field(default_factory=dict)  # Plattform → Streams von Register-Streamern
    outreach: list[LiveStream] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)


class Discovery:
    def __init__(self, cfg: Config, twitch: TwitchClient | None, kick: KickClient | None):
        self.cfg = cfg
        self.twitch = twitch
        self.kick = kick
        self._game_id: str | None = None
        self._kick_categories: list[int] | None = None
        self._extra_games: list[str] | None = None
        self._extra_kick: list[int] | None = None

    @classmethod
    def from_env(cls, cfg: Config, http: httpx.Client) -> Discovery:
        tw = kc = None
        if secret("TWITCH_CLIENT_ID") and secret("TWITCH_CLIENT_SECRET"):
            tw = TwitchClient(secret("TWITCH_CLIENT_ID"), secret("TWITCH_CLIENT_SECRET"), http)
        if secret("KICK_CLIENT_ID") and secret("KICK_CLIENT_SECRET"):
            kc = KickClient(secret("KICK_CLIENT_ID"), secret("KICK_CLIENT_SECRET"), http)
        return cls(cfg, tw, kc)

    def fetch(self, twitch_logins: list[str], kick_logins: set[str]) -> Fetched:
        d = self.cfg.discovery
        res = Fetched()
        if self.twitch:
            try:
                if self._game_id is None:
                    self._game_id = self.twitch.game_id(d.twitch_game)
                live = self.twitch.streams(user_logins=twitch_logins) if twitch_logins else []
                if d.gta_only:
                    live = [s for s in live if (s.game or "").lower() == d.twitch_game.lower()]
                res.register["twitch"] = live
                if self._extra_games is None:
                    self._extra_games = [g for g in (self.twitch.game_id(n) for n in d.outreach.extra_twitch_games) if g]
                for gid in ([self._game_id] if self._game_id else []) + self._extra_games:
                    res.outreach += self.twitch.streams(
                        game_id=gid, languages=d.outreach.languages,
                        max_pages=d.max_outreach_pages, stop_below_viewers=d.outreach.min_viewers,
                    )
            except Exception as exc:
                res.errors["twitch"] = f"{type(exc).__name__}: {exc}"
        if self.kick:
            try:
                if not self._kick_categories:
                    self._kick_categories = self.kick.category_ids(d.kick_categories)
                streams = self.kick.livestreams(self._kick_categories, max_pages=d.max_outreach_pages)
                res.register["kick"] = [s for s in streams if s.login in kick_logins]
                res.outreach += streams
                if self._extra_kick is None:
                    self._extra_kick = [c for c in self.kick.category_ids(d.outreach.extra_kick_categories)
                                        if c not in self._kick_categories]
                if self._extra_kick:
                    res.outreach += self.kick.livestreams(self._extra_kick, languages=d.outreach.languages,
                                                          max_pages=d.max_outreach_pages)
            except Exception as exc:
                res.errors["kick"] = f"{type(exc).__name__}: {exc}"
        return res


def register_logins(conn: sqlite3.Connection) -> tuple[list[str], set[str]]:
    """Twitch-/Kick-Logins aller Streamer, die nicht gesperrt sind."""
    rows = conn.execute("SELECT platform, lower(login) AS login FROM streamers WHERE status IN ('allowed','watch','unknown')")
    tw, kk = [], set()
    for r in rows:
        if r["platform"] == "twitch":
            tw.append(r["login"])
        elif r["platform"] == "kick":
            kk.add(r["login"])
    return tw, kk


async def process(conn: sqlite3.Connection, cfg: Config, fetched: Fetched, notify: Notify, now: datetime | None = None) -> dict[str, int]:
    now = now or utcnow()
    stats = {"live": 0, "eligible": 0, "outreach": 0}
    for platform, streams in fetched.register.items():
        seen_ids = []
        for s in streams:
            st = conn.execute(
                "SELECT * FROM streamers WHERE platform = ? AND lower(login) = ?", (platform, s.login)
            ).fetchone()
            if st is None:
                continue
            stats["live"] += 1
            if not st["platform_user_id"]:
                conn.execute("UPDATE streamers SET platform_user_id = ? WHERE id = ?", (s.user_id, st["id"]))
            best = eligibility(conn, st["id"], platform, now, cfg.ingest.allow_recorder)
            prio = priority(s, pay_factor(conn, best[0]) if best else 0.0, now)
            old = conn.execute(
                "SELECT * FROM streams WHERE platform = ? AND platform_stream_id = ?", (platform, s.stream_id)
            ).fetchone()
            values = (st["id"], s.title, s.game, iso(s.started_at), s.viewer_count, s.language, prio,
                      best[0].permission_id if best else None, best[1] if best else None, iso(now))
            if old is None:
                conn.execute(
                    "INSERT INTO streams (streamer_id, title, game, started_at, viewer_count, language, priority, "
                    "eligible_permission_id, ingest_mode, last_seen_at, platform, platform_stream_id, peak_viewers) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    values + (platform, s.stream_id, s.viewer_count),
                )
            else:
                conn.execute(
                    "UPDATE streams SET streamer_id = ?, title = ?, game = ?, started_at = ?, viewer_count = ?, "
                    "language = ?, priority = ?, eligible_permission_id = ?, ingest_mode = ?, last_seen_at = ?, "
                    "peak_viewers = MAX(COALESCE(peak_viewers, 0), ?), ended_at = NULL WHERE id = ?",
                    values + (s.viewer_count, old["id"]),
                )
            seen_ids.append(s.stream_id)
            stats["eligible"] += best is not None
            newly_eligible = best and (old is None or old["eligible_permission_id"] is None)
            if newly_eligible:
                d, mode = best
                extra = f", Kampagne #{d.rules.campaign_id}" if d.rules.campaign_id else ""
                await notify(
                    f"LIVE + erlaubt: {s.display_name} ({platform}) · {s.viewer_count} Zuschauer\n{s.title[:100]}\n"
                    f"Erlaubnis #{d.permission_id} ({d.rules.kind}{extra}) · Ingest: {mode}", [])
                audit(conn, "discovery", "discovery.live_eligible", f"streamer:{st['id']}", "eligible",
                      details={"stream": s.stream_id, "permission_id": d.permission_id, "mode": mode})
            elif old is None and best is None and st["status"] == "watch":
                await notify(
                    f"{s.display_name} streamt GTA 6 ({platform}, {s.viewer_count} Zuschauer) – keine aktive Erlaubnis. "
                    f"Läuft dafür eine Kampagne? Dann beitreten und `./clips campaigns join <id>`.", [])
        # Streams dieser Plattform, die nicht mehr live sind, beenden
        q = "UPDATE streams SET ended_at = ? WHERE platform = ? AND ended_at IS NULL"
        args: list = [iso(now), platform]
        if seen_ids:
            q += " AND platform_stream_id NOT IN (%s)" % ",".join("?" * len(seen_ids))
            args += seen_ids
        conn.execute(q, args)
    stats["outreach"] = outreach.record_candidates(conn, cfg, fetched.outreach)
    for platform, err in fetched.errors.items():
        log.warning("discovery_failed", extra={"platform": platform, "error": err})
        audit(conn, "discovery", "discovery.error", platform, "error", err)
    return stats


def watchlist(conn: sqlite3.Connection, limit: int) -> list[sqlite3.Row]:
    """Erlaubte Live-Streams, beste zuerst – Grundlage für den Ingest (M4)."""
    return conn.execute(
        "SELECT st.*, s.login, s.display_name, s.platform AS streamer_platform FROM streams st "
        "JOIN streamers s ON s.id = st.streamer_id "
        "WHERE st.ended_at IS NULL AND st.eligible_permission_id IS NOT NULL ORDER BY st.priority DESC LIMIT ?",
        (limit,),
    ).fetchall()


async def send_outreach(conn: sqlite3.Connection, cfg: Config, notify: Notify, notify_html: Notify | None,
                        limit: int = 15) -> int:
    """Outreach-Liste erzeugen und je Kanal eine fertige Nachricht schicken (Knopf „Angeschrieben“)."""
    from clips.editor.llm import LLM
    from clips.ingest import tokens

    editor = tokens.load(cfg, "twitch-editor") or {}
    path, rows, messages = await asyncio.to_thread(outreach.export, conn, cfg, None, LLM(conn, cfg), editor.get("login"))
    if not path:
        return 0
    await notify(outreach.summary(path, rows, limit), [])
    if notify_html is not None:
        top = rows[:limit]
        for n, r in enumerate(top, 1):
            await notify_html(outreach.telegram_card(r, messages[r["id"]], n, len(top)),
                              [("Angeschrieben", f"contacted:out:{r['id']}")])
    return len(rows)


def make_handlers(conn: sqlite3.Connection, cfg: Config, notify: Notify, http: httpx.Client,
                  notify_html: Notify | None = None) -> dict[str, jobs.Handler]:
    disc = Discovery.from_env(cfg, http)
    warned = {"missing": False}

    async def poll(payload: dict) -> None:
        jobs.ensure_scheduled(conn, JOB_KIND, utcnow() + timedelta(seconds=cfg.discovery.interval_s))
        if not disc.twitch and not disc.kick:
            if not warned["missing"]:
                warned["missing"] = True
                await notify("Discovery wartet: Twitch- und Kick-Zugangsdaten fehlen in .env.", [])
            return
        tw, kk = register_logins(conn)
        fetched = await asyncio.to_thread(disc.fetch, tw, kk)
        await process(conn, cfg, fetched, notify)
        if fetched.errors and not fetched.register:
            raise RuntimeError("Discovery fehlgeschlagen: " + "; ".join(fetched.errors.values()))

    async def export(payload: dict) -> None:
        jobs.ensure_scheduled(conn, outreach.EXPORT_JOB, outreach.next_run(cfg))
        await send_outreach(conn, cfg, notify, notify_html)

    return {JOB_KIND: poll, outreach.EXPORT_JOB: export}


def schedule(conn: sqlite3.Connection, cfg: Config) -> None:
    jobs.ensure_scheduled(conn, JOB_KIND)
    jobs.ensure_scheduled(conn, outreach.EXPORT_JOB, outreach.next_run(cfg))
