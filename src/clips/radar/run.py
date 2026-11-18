"""Themenradar (Andy, 18.11.): täglich die meistgesehenen GTA-Clips der letzten 24 Stunden auf Twitch (offizielle
Helix-API „Get Clips“), Haiku fasst die Themen zusammen und schreibt ein Trend-Karussell („Die meistgesehenen
GTA-Momente heute“) für jede Sprache mit verbundenem Konto. Andy bekommt Themen, Karussell (Freigabe-Knopf wie beim
Launch-Karussell) und die viralen Streamer, die noch nicht angefragt sind.

Rechte: Das Karussell nutzt nur Text (Streamer-Name, sinngemäßer Moment, Aufrufe) auf eigener Grafik, kein Footage.
Reddit fehlt als Quelle: Die Reddit-Daten-API vergibt seit Nov. 2025 Zugang nur auf Antrag (Responsible Builder
Policy), anonyme Abrufe sperrt Reddit; der AnythingMCP-Connector kann nur Reddit Ads lesen.
"""

from __future__ import annotations

import csv
import json
import random
import re
import sqlite3
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel

from clips.carousel import render, review
from clips.core import jobs
from clips.core.config import ROOT, Config, secret
from clips.core.db import utcnow
from clips.rights.rules import LANGUAGES

JOB = "radar.daily"
SPOILER = re.compile(r"\b(spoiler|ending|ende|final\s+mission|letzte\s+mission|story|cutscene|leak\w*)\b", re.I)
Notify = Callable[[str, list[tuple[str, str]]], Awaitable[None]]


@dataclass
class Item:
    streamer: str
    login: str
    title: str
    views: int
    language: str
    url: str


class Idea(BaseModel):
    titel: str
    warum: str


class Slides(BaseModel):
    kicker: str
    gross: str
    unterzeile: str
    intro_titel: str
    intro_text: str
    liste1_titel: str
    liste1: list[str]
    liste2_titel: str
    liste2: list[str]
    caption: str
    hashtags: list[str]


class Karussell(BaseModel):
    de: Slides
    en: Slides


class Radar(BaseModel):
    themen: list[Idea]
    karussell: Karussell


_S = {"type": "string"}
_LIST = {"type": "array", "items": _S}
_SLIDES = {"type": "object", "additionalProperties": False, "required": list(Slides.model_fields),
           "properties": {k: (_LIST if k in ("liste1", "liste2", "hashtags") else _S) for k in Slides.model_fields}}
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["themen", "karussell"],
    "properties": {
        "themen": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                               "required": ["titel", "warum"], "properties": {"titel": _S, "warum": _S}}},
        "karussell": {"type": "object", "additionalProperties": False, "required": ["de", "en"],
                      "properties": {"de": _SLIDES, "en": _SLIDES}},
    },
}

# Höchstlängen je Bildtext (passend zu den Schriftgrößen in carousel.render.page_html)
LIMITS = {"kicker": 10, "gross": 7, "unterzeile": 30, "intro_titel": 24, "intro_text": 110, "liste1_titel": 16,
          "liste2_titel": 16, "item": 38, "caption": 400}
TAG = {"de": "{g} · TRENDS {d:%d.%m.}", "en": "{g} · TRENDS {d:%b %d}"}
PILL = {"de": "Jeden Tag neue Clips", "en": "New clips every day"}


def _cut(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def collect(cfg: Config, twitch, now: datetime | None = None) -> list[Item]:
    """Meistgesehene Clips der letzten 24 h; vor dem Release auch GTA V (dort laufen die GTA-Streams noch)."""
    now = now or utcnow()
    names = [cfg.discovery.twitch_game]
    if now < cfg.release_at:
        names += cfg.discovery.outreach.extra_twitch_games
    items: dict[tuple[str, str], Item] = {}
    for name in names:
        gid = twitch.game_id(name)
        for c in (twitch.clips(gid, now - timedelta(hours=24)) if gid else []):
            lang = (c.get("language") or "").lower()
            title = (c.get("title") or "").strip()
            views = int(c.get("view_count") or 0)
            if lang not in LANGUAGES or not title or SPOILER.search(title) or views < cfg.radar.min_views:
                continue
            key = (c.get("broadcaster_name", "").lower(), title.lower())
            if key not in items or items[key].views < views:
                items[key] = Item(c.get("broadcaster_name") or "?", (c.get("broadcaster_name") or "").lower(),
                                  title, views, lang, c.get("url") or "")
    return sorted(items.values(), key=lambda i: -i.views)[: cfg.radar.top_n]


def texts_for(lang: str, s: Slides, day: datetime, game: str = "GTA VI") -> render.Texts:
    base = render.TEXTS[lang]

    def items(xs: list[str]) -> tuple[str, str, str, str]:
        cut = [_cut(x, LIMITS["item"]) for x in xs if x.strip()][:4]
        return tuple(cut + [""] * (4 - len(cut)))  # type: ignore[return-value]

    tags = " ".join(t if t.startswith("#") else f"#{t}" for t in s.hashtags[:8] if " " not in t.strip())
    caption = f"{_cut(s.caption, LIMITS['caption'])}\n\n{base.disclaimer.replace(' · ', ', ')}.\n\n{tags}".strip()
    return replace(
        base, tag=TAG[lang].format(g=game, d=day), countdown_pre=_cut(s.kicker, LIMITS["kicker"]),
        countdown_big=_cut(s.gross, LIMITS["gross"]), countdown_post=_cut(s.unterzeile, LIMITS["unterzeile"]),
        intro_head=_cut(s.intro_titel, LIMITS["intro_titel"]), intro_body=_cut(s.intro_text, LIMITS["intro_text"]),
        expect_head=_cut(s.liste1_titel, LIMITS["liste1_titel"]), expect=items(s.liste1),
        fair_head=_cut(s.liste2_titel, LIMITS["liste2_titel"]), fair=items(s.liste2),
        cta_pill=PILL[lang], caption=caption, icons=("▶", "★"))


def contacted_names(cfg: Config) -> set[str]:
    """Kanäle aus den von Hand gepflegten Kontaktlisten (data/outreach/kontakte-*.csv, Spalte „kanal“)."""
    names: set[str] = set()
    for path in (cfg.data_path / "outreach").glob("kontakte-*.csv"):
        with open(path, encoding="utf-8") as fh:
            names |= {row["kanal"].strip().lower() for row in csv.DictReader(fh, delimiter=";") if row.get("kanal")}
    return names


def viral_without_consent(conn: sqlite3.Connection, cfg: Config, items: list[Item], limit: int = 5) -> list[Item]:
    out, seen = [], contacted_names(cfg)
    for i in items:
        if i.login in seen:
            continue
        seen.add(i.login)
        if conn.execute("SELECT 1 FROM streamers WHERE platform = 'twitch' AND lower(login) = ?", (i.login,)).fetchone():
            continue
        if conn.execute("SELECT 1 FROM outreach_candidates WHERE platform = 'twitch' AND login = ? "
                        "AND contacted_at IS NOT NULL", (i.login,)).fetchone():
            continue
        out.append(i)
        if len(out) >= limit:
            break
    return out


def _k(n: int) -> str:
    return f"{n / 1000:.0f}k" if n >= 1000 else str(n)


async def run(conn: sqlite3.Connection, cfg: Config, twitch, llm, notify: Notify,
              send_carousel: Callable[[int], Awaitable[None]], now: datetime | None = None) -> list[int]:
    now = now or utcnow()
    day = now.astimezone(ZoneInfo(cfg.timezone))
    slug = f"radar-{day:%Y%m%d}"
    if conn.execute("SELECT 1 FROM carousels WHERE slug = ?", (slug,)).fetchone():
        return []
    items = collect(cfg, twitch, now)
    if len(items) < 5:
        await notify(f"Themenradar: nur {len(items)} passende GTA-Clips in den letzten 24 h, heute kein Karussell.", [])
        return []
    data = [{"nr": n, "streamer": i.streamer, "titel": i.title, "aufrufe": i.views, "sprache": i.language}
            for n, i in enumerate(items, 1)]
    out = llm.structured(model=cfg.editor.prefilter_model, purpose="radar",
                         system=(ROOT / "prompts" / "radar.md").read_text(encoding="utf-8"), schema=SCHEMA,
                         out=Radar, effort="low", max_tokens=4000,
                         content=[{"type": "text", "text": json.dumps(data, ensure_ascii=False)}])
    if out is None:
        await notify("Themenradar: Auswertung fehlgeschlagen, heute kein Karussell.", [])
        return []
    lines = [f"Themenradar ({day:%d.%m.}): {len(items)} meistgesehene GTA-Clips auf Twitch, letzte 24 h"]
    lines += [f"{n}. {t.titel} – {t.warum}" for n, t in enumerate(out.themen[:3], 1)]
    viral = viral_without_consent(conn, cfg, items)
    if viral:
        lines.append("Oben dabei, aber noch nicht angefragt: " + ", ".join(f"{i.streamer} ({_k(i.views)})" for i in viral))
    langs = [r[0] for r in conn.execute(
        "SELECT DISTINCT language FROM accounts WHERE status = 'active' AND platform IN ('tiktok', 'instagram') "
        "ORDER BY language")]
    lines.append(f"Trend-Karussell folgt zur Freigabe ({', '.join(l.upper() for l in langs)})." if langs
                 else "Kein Konto verbunden, deshalb kein Karussell.")
    await notify("\n".join(lines), [])
    created = []
    for lang in langs:
        texts = texts_for(lang, getattr(out.karussell, lang), day, "GTA VI" if now >= cfg.release_at else "GTA")
        cid = review.create(conn, cfg, slug, lang, texts, seed=random.randint(1, 10_000))
        created.append(cid)
        await send_carousel(cid)
    return created


def next_run(cfg: Config, now: datetime | None = None) -> datetime:
    tz = ZoneInfo(cfg.timezone)
    local = (now or utcnow()).astimezone(tz)
    target = datetime.combine(local.date(), time(cfg.radar.report_hour), tz)
    return target if target > local else target + timedelta(days=1)


def make_handlers(conn: sqlite3.Connection, cfg: Config, notify: Notify, http: httpx.Client,
                  send_carousel: Callable[[int], Awaitable[None]]) -> dict[str, jobs.Handler]:
    from clips.discovery.twitch import TwitchClient
    from clips.editor.llm import LLM

    async def handler(payload: dict) -> None:
        jobs.ensure_scheduled(conn, JOB, next_run(cfg))
        if not (secret("TWITCH_CLIENT_ID") and secret("TWITCH_CLIENT_SECRET")):
            await notify("Themenradar wartet: Twitch-Zugangsdaten fehlen in .env.", [])
            return
        twitch = TwitchClient(secret("TWITCH_CLIENT_ID"), secret("TWITCH_CLIENT_SECRET"), http)
        await run(conn, cfg, twitch, LLM(conn, cfg), notify, send_carousel)

    return {JOB: handler}


def schedule(conn: sqlite3.Connection, cfg: Config) -> None:
    jobs.ensure_scheduled(conn, JOB, next_run(cfg))
