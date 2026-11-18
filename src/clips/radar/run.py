"""Themenradar (Andy, 18.11.): täglich um 16 Uhr drei Post-Ideen aus Twitch-Daten (offizielle Helix-API): die GTA-Streams,
die gerade laufen (Zuschauer je Stream und gesamt), und die meistgesehenen GTA-Clips der letzten 24 Stunden.
Haiku schlägt drei Bild-Karussells vor, die für sich allein Sinn ergeben (Zahlen, Ranglisten, Community-Fragen –
keine unverständlichen Clip-Titel, Andys Rückmeldung zum ersten Lauf). Andy wählt per Knopf „Bauen“; erst dann wird
das Karussell für jede Sprache mit verbundenem Konto gerendert und kommt wie das Launch-Karussell zur Freigabe.

Rechte: nur Text (Name, Zahlen, sinngemäßer Moment) auf eigener Grafik, kein Footage.
Reddit fehlt als Quelle: Die Reddit-Daten-API vergibt Zugang nur auf Antrag (Responsible Builder Policy), anonyme
Abrufe sperrt Reddit; der AnythingMCP-Connector kann nur Reddit Ads lesen.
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
from clips.core.audit import audit
from clips.core.config import ROOT, Config, secret
from clips.core.db import iso, utcnow
from clips.rights.rules import LANGUAGES

JOB = "radar.daily"
BUILD_JOB = "radar.build"
SPOILER = re.compile(r"\b(spoiler|ending|ende|final\s+mission|letzte\s+mission|story|cutscene|leak\w*)\b", re.I)
Notify = Callable[[str, list[tuple[str, str]]], Awaitable[None]]
SendCarousel = Callable[[int], Awaitable[None]]


@dataclass
class Item:
    streamer: str
    login: str
    title: str
    views: int
    language: str
    url: str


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


class Vorschlag(BaseModel):
    titel: str
    warum: str
    de: Slides
    en: Slides


class Radar(BaseModel):
    vorschlaege: list[Vorschlag]


_S = {"type": "string"}
_LIST = {"type": "array", "items": _S}
_SLIDES = {"type": "object", "additionalProperties": False, "required": list(Slides.model_fields),
           "properties": {k: (_LIST if k in ("liste1", "liste2", "hashtags") else _S) for k in Slides.model_fields}}
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["vorschlaege"],
    "properties": {"vorschlaege": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["titel", "warum", "de", "en"],
        "properties": {"titel": _S, "warum": _S, "de": _SLIDES, "en": _SLIDES}}}},
}

# Höchstlängen je Bildtext (passend zu den Schriftgrößen in carousel.render.page_html)
LIMITS = {"kicker": 10, "gross": 7, "unterzeile": 30, "intro_titel": 24, "intro_text": 110, "liste1_titel": 16,
          "liste2_titel": 16, "item": 38, "caption": 400}
TAG = {"de": "{g} · RADAR {d:%d.%m.}", "en": "{g} · RADAR {d:%b %d}"}
PILL = {"de": "Jeden Tag neue Clips", "en": "New clips every day"}


def _cut(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _games(cfg: Config, now: datetime) -> list[str]:
    """Vor dem Release auch GTA V (dort laufen die GTA-Streams noch)."""
    return [cfg.discovery.twitch_game] + (cfg.discovery.outreach.extra_twitch_games if now < cfg.release_at else [])


def collect(cfg: Config, twitch, now: datetime | None = None) -> list[Item]:
    """Meistgesehene Clips der letzten 24 h (DE/EN, ohne Spoiler-Wörter, ab `radar.min_views`)."""
    now = now or utcnow()
    items: dict[tuple[str, str], Item] = {}
    for name in _games(cfg, now):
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


def live_stats(cfg: Config, twitch, now: datetime | None = None) -> list[dict]:
    """Je Spiel: Zuschauer gesamt, Zahl der Kanäle, größte Streams gesamt und auf Deutsch (Twitch, gerade live)."""
    now = now or utcnow()
    out = []
    for name in _games(cfg, now):
        gid = twitch.game_id(name)
        streams = twitch.streams(game_id=gid, max_pages=10) if gid else []
        if not streams:
            continue
        top = sorted(streams, key=lambda s: -s.viewer_count)
        out.append({
            "spiel": name, "zuschauer_gesamt": sum(s.viewer_count for s in streams), "kanaele": len(streams),
            "groesste": [{"streamer": s.display_name, "zuschauer": s.viewer_count, "sprache": s.language}
                         for s in top[:8]],
            "groesste_deutsch": [{"streamer": s.display_name, "zuschauer": s.viewer_count}
                                 for s in top if (s.language or "") == "de"][:5],
        })
    return out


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


def preview(v: Vorschlag) -> str:
    s = v.de
    return (f"{v.titel}\n{v.warum}\n"
            f"Bild 1: {s.kicker} {s.gross} – {s.unterzeile}\nBild 2: {s.intro_titel} – {s.intro_text}\n"
            f"Bild 3: {s.liste1_titel}: {' · '.join(s.liste1[:4])}\nBild 4: {s.liste2_titel}: {' · '.join(s.liste2[:4])}")


async def run(conn: sqlite3.Connection, cfg: Config, twitch, llm, notify: Notify,
              now: datetime | None = None) -> list[int]:
    """Drei Post-Ideen als Telegram-Nachrichten mit Knopf „Bauen“. Gibt die Ideen-IDs zurück."""
    now = now or utcnow()
    day = now.astimezone(ZoneInfo(cfg.timezone))
    if conn.execute("SELECT 1 FROM radar_ideas WHERE day = ?", (f"{day:%Y-%m-%d}",)).fetchone():
        return []
    items, live = collect(cfg, twitch, now), live_stats(cfg, twitch, now)
    if len(items) < 5 and not live:
        await notify("Themenradar: zu wenig GTA-Daten auf Twitch, heute keine Vorschläge.", [])
        return []
    tz = ZoneInfo(cfg.timezone)
    data = {"release": f"{cfg.release_at.astimezone(tz):%d.%m.%Y %H:%M} Uhr deutscher Zeit",
            "jetzt": f"{now.astimezone(tz):%d.%m.%Y %H:%M} Uhr deutscher Zeit", "live": live,
            "clips": [{"streamer": i.streamer, "titel": i.title, "aufrufe": i.views, "sprache": i.language}
                      for i in items]}
    out = llm.structured(model=cfg.editor.prefilter_model, purpose="radar",
                         system=(ROOT / "prompts" / "radar.md").read_text(encoding="utf-8"), schema=SCHEMA,
                         out=Radar, effort="low", max_tokens=6000,
                         content=[{"type": "text", "text": json.dumps(data, ensure_ascii=False)}])
    if out is None or not out.vorschlaege:
        await notify("Themenradar: Auswertung fehlgeschlagen, heute keine Vorschläge.", [])
        return []
    head = [f"Themenradar {day:%d.%m.}: drei Post-Ideen aus Twitch-Daten ({len(items)} Top-Clips der letzten 24 h"
            + (f", {_k(sum(g['zuschauer_gesamt'] for g in live))} Zuschauer gerade live)" if live else ")")]
    viral = viral_without_consent(conn, cfg, items)
    if viral:
        head.append("Oben dabei, aber noch nicht angefragt: " + ", ".join(f"{i.streamer} ({_k(i.views)})" for i in viral))
    head.append("„Bauen“ rendert das Karussell und schickt es dir zur Freigabe.")
    await notify("\n".join(head), [])
    ids = []
    for n, v in enumerate(out.vorschlaege[:3], 1):
        iid = conn.execute("INSERT INTO radar_ideas (day, idea_json, created_at) VALUES (?,?,?)",
                           (f"{day:%Y-%m-%d}", v.model_dump_json(), iso(now))).lastrowid
        ids.append(iid)
        await notify(f"Idee {n}: {preview(v)}", [("Bauen", f"build:radar:{iid}")])
    return ids


def choose(conn: sqlite3.Connection, idea_id: int) -> str:
    """Telegram-Knopf „Bauen“: Idee vormerken, der Job rendert."""
    row = conn.execute("SELECT status FROM radar_ideas WHERE id = ?", (idea_id,)).fetchone()
    if row is None:
        return f"Idee #{idea_id} nicht gefunden."
    if row["status"] != "proposed":
        return f"Idee #{idea_id} ist schon in Arbeit oder gebaut."
    conn.execute("UPDATE radar_ideas SET status = 'building' WHERE id = ?", (idea_id,))
    audit(conn, "andy:telegram", "radar.build", f"radar_idea:{idea_id}", "building")
    jobs.enqueue(conn, BUILD_JOB, {"idea_id": idea_id})
    return f"Idee #{idea_id}: Karussell wird gebaut, kommt gleich zur Freigabe."


async def build(conn: sqlite3.Connection, cfg: Config, idea_id: int, send_carousel: SendCarousel,
                notify: Notify, now: datetime | None = None) -> list[int]:
    now = now or utcnow()
    row = conn.execute("SELECT * FROM radar_ideas WHERE id = ?", (idea_id,)).fetchone()
    if row is None or row["status"] != "building":
        return []
    v = Vorschlag.model_validate_json(row["idea_json"])
    langs = [r[0] for r in conn.execute(
        "SELECT DISTINCT language FROM accounts WHERE status = 'active' AND platform IN ('tiktok', 'instagram') "
        "ORDER BY language")]
    if not langs:
        conn.execute("UPDATE radar_ideas SET status = 'failed' WHERE id = ?", (idea_id,))
        await notify(f"Idee #{idea_id}: kein Konto verbunden, nichts gebaut.", [])
        return []
    day = now.astimezone(ZoneInfo(cfg.timezone))
    game = "GTA VI" if now >= cfg.release_at else "GTA"
    created = []
    for lang in langs:
        cid = review.create(conn, cfg, f"radar-{idea_id}", lang, texts_for(lang, getattr(v, lang), day, game),
                            seed=random.randint(1, 10_000))
        created.append(cid)
        await send_carousel(cid)
    conn.execute("UPDATE radar_ideas SET status = 'built' WHERE id = ?", (idea_id,))
    return created


def next_run(cfg: Config, now: datetime | None = None) -> datetime:
    tz = ZoneInfo(cfg.timezone)
    local = (now or utcnow()).astimezone(tz)
    target = datetime.combine(local.date(), time(cfg.radar.report_hour), tz)
    return target if target > local else target + timedelta(days=1)


def make_handlers(conn: sqlite3.Connection, cfg: Config, notify: Notify, http: httpx.Client,
                  send_carousel: SendCarousel) -> dict[str, jobs.Handler]:
    from clips.discovery.twitch import TwitchClient
    from clips.editor.llm import LLM

    async def daily(payload: dict) -> None:
        jobs.ensure_scheduled(conn, JOB, next_run(cfg))
        if not (secret("TWITCH_CLIENT_ID") and secret("TWITCH_CLIENT_SECRET")):
            await notify("Themenradar wartet: Twitch-Zugangsdaten fehlen in .env.", [])
            return
        twitch = TwitchClient(secret("TWITCH_CLIENT_ID"), secret("TWITCH_CLIENT_SECRET"), http)
        await run(conn, cfg, twitch, LLM(conn, cfg), notify)

    async def build_job(payload: dict) -> None:
        await build(conn, cfg, int(payload["idea_id"]), send_carousel, notify)

    return {JOB: daily, BUILD_JOB: build_job}


def schedule(conn: sqlite3.Connection, cfg: Config) -> None:
    jobs.ensure_scheduled(conn, JOB, next_run(cfg))
