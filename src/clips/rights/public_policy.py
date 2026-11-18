"""Öffentliche Clip-Erlaubnis (Regel-Vorschlag Punkt 1, Andy 18.11.): Sätze wie „Clips erlaubt“ oder „feel free to
clip“ in der Kanal-Beschreibung zählen wie eine Zusage – aber erst nach Andys Knopfdruck (fail-closed bleibt).

Quelle: Twitch Helix „Get Users“ (`description`, offizielle API), alle 30 Minuten für live GTA-Kanäle (DE und EN),
jeder Kanal höchstens einmal pro Woche. Panels liefert die API nicht; einen Fund aus einem Panel trägt man per CLI ein
(`clips rights add-permission --kind public_statement` mit Screenshot als Nachweis).
Im Zweifel kein Fund: Jede Einschränkung („nur mit Absprache“, „keine Reuploads“) verwirft die Stelle.
"""

from __future__ import annotations

import json
import re
import sqlite3
import tempfile
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import httpx

from clips.core import jobs
from clips.core.config import Config, secret
from clips.core.db import iso, parse_iso, utcnow
from clips.rights import registry
from clips.rights.rules import LANGUAGES

SCAN_JOB = "rights.public_scan"
SCAN_EVERY = timedelta(minutes=30)
RECHECK = timedelta(days=7)
MIN_VIEWERS = 50
MAX_PROPOSALS = 5  # je Durchlauf, damit Telegram nicht überläuft
TARGETS = ("tiktok", "youtube", "instagram")

_CLIPS = r"clip(?:s|pen|ping)?"
POSITIVE = [re.compile(p, re.I) for p in (
    rf"\b{_CLIPS}\s+(?:sind\s+|ist\s+)?(?:ausdrücklich\s+|gerne?\s+|sehr\s+)?(?:erlaubt|erwünscht|willkommen|gern gesehen)",
    r"\b(?:ihr\s+)?(?:dürft|darfst|könnt|kannst)\s+(?:gerne?\s+|jederzeit\s+)?(?:\w+\s+){0,4}?"
    r"(?:clippen|clips?\s+(?:machen|posten|hochladen|erstellen|nutzen|verwenden))",
    r"\bclipper\s+(?:sind\s+)?(?:willkommen|erwünscht)",
    r"\bfeel\s+free\s+to\s+(?:clip|make\s+clips|post\s+clips|use\s+(?:my\s+)?clips)",
    rf"\b{_CLIPS}\s+(?:is\s+|are\s+)?(?:allowed|welcome|encouraged|permitted)",
    r"\byou\s+(?:can|may)\s+(?:freely\s+)?(?:clip|post\s+clips|make\s+clips|use\s+(?:my\s+)?clips)",
    r"\bclippers?\s+(?:are\s+)?welcome",
)]
NEGATIVE = [re.compile(p, re.I) for p in (
    r"\bkeine\s+clips", r"\bnicht\s+(?:clippen|reuploaden)", rf"\b{_CLIPS}\s+(?:sind\s+|ist\s+)?(?:nicht|verboten|untersagt)",
    r"\bkein(?:e|en)?\s+re-?uploads?", r"\bnur\s+(?:mit|nach)\s+(?:erlaubnis|absprache|rücksprache)",
    r"\b(?:frag|fragt|fragen)\s+(?:mich\s+)?(?:bitte\s+)?vorher",
    r"\bno\s+(?:clips|clipping|re-?uploads?|reposts?)", r"\b(?:do\s+not|don'?t)\s+(?:clip|re-?upload|repost)",
    rf"\b{_CLIPS}\s+(?:are\s+|is\s+)?(?:not\s+allowed|prohibited|forbidden)", r"\bwithout\s+(?:my\s+)?permission",
    r"\bask\s+(?:me\s+)?(?:before|first)",
)]


def _excluded(text: str, platform: str) -> bool:
    return re.search(rf"\b(?:nicht|kein\w*|außer|no|not|except)\s+(?:auf\s+|on\s+)?{platform}", text, re.I) is not None


def _only(text: str) -> str | None:
    m = re.search(r"\b(?:nur|only)\s+(?:auf\s+|on\s+)?(tiktok|youtube|instagram)", text, re.I)
    return m.group(1).lower() if m else None


@dataclass
class Finding:
    quote: str
    targets: list[str]


def detect(text: str | None) -> Finding | None:
    t = " ".join((text or "").split())
    if not t or any(n.search(t) for n in NEGATIVE):
        return None
    for p in POSITIVE:
        m = p.search(t)
        if m is None:
            continue
        only = _only(t)
        targets = [only] if only else [x for x in TARGETS if not _excluded(t, x)]
        if not targets:
            return None
        return Finding(t[max(0, m.start() - 60):m.end() + 60].strip(), targets)
    return None


def propose(conn: sqlite3.Connection, cfg: Config, platform: str, login: str, display_name: str, language: str | None,
            text: str, source_url: str, actor: str = "discovery") -> tuple[int | None, str]:
    """Legt bei einem Fund einen Erlaubnis-Entwurf an (aktiv erst nach Andys Knopf). Gibt (ID, Telegram-Text) zurück."""
    found = detect(text)
    lang = (language or "").lower()
    if found is None or lang not in LANGUAGES:
        return None, ""
    login = login.lower()
    s = conn.execute("SELECT * FROM streamers WHERE platform = ? AND lower(login) = ?", (platform, login)).fetchone()
    if s is not None:
        if s["status"] == "blocked" or conn.execute(
                "SELECT 1 FROM permissions WHERE streamer_id = ? AND (revoked_at IS NULL OR kind = 'public_statement')",
                (s["id"],)).fetchone():
            return None, ""  # schon geregelt oder von Andy verworfen
        sid = s["id"]
    else:
        sid = registry.add_streamer(conn, platform, login, display_name, language=lang, status="watch", actor=actor)
    tmp_dir = cfg.data_path / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".json", dir=tmp_dir, delete=False, encoding="utf-8") as fh:
        json.dump({"quelle": source_url, "abgerufen": iso(utcnow()), "api": "Twitch Helix Get Users",
                   "beschreibung": text, "fundstelle": found.quote}, fh, ensure_ascii=False, indent=1)
    evidence = registry.store_evidence(Path(fh.name), cfg.data_path / "evidence")
    Path(fh.name).unlink(missing_ok=True)
    pid = registry.add_permission(
        conn, sid, "public_statement", found.targets, [lang], ["recorder"], evidence_path=evidence,
        evidence_url=source_url, credit_required=True, notes=f"öffentliche Clip-Erlaubnis: „{found.quote[:200]}“",
        actor=actor)
    msg = (f"Öffentliche Clip-Erlaubnis gefunden: {display_name} ({platform}, {lang.upper()})\n{source_url}\n"
           f"„{found.quote}“\nZiele: {', '.join(found.targets)} · immer mit Credit · Mitschnitt erlaubt\n"
           f"Übernehmen = zählt wie eine Zusage (Erlaubnis #{pid}).")
    return pid, msg


async def scan(conn: sqlite3.Connection, cfg: Config, twitch, notify) -> int:
    """Live GTA-Kanäle (DE/EN) holen, Beschreibungen prüfen, Funde als Entwurf an Andy schicken."""
    d = cfg.discovery
    streams = []
    for name in [d.twitch_game, *d.outreach.extra_twitch_games]:
        gid = twitch.game_id(name)
        if gid:
            streams += twitch.streams(game_id=gid, languages=list(LANGUAGES), max_pages=3, stop_below_viewers=MIN_VIEWERS)
    cutoff = utcnow() - RECHECK
    todo, seen = [], set()
    for s in streams:
        if s.viewer_count < MIN_VIEWERS or s.login in seen:
            continue
        seen.add(s.login)
        row = conn.execute("SELECT checked_at FROM policy_checks WHERE platform = 'twitch' AND login = ?",
                           (s.login,)).fetchone()
        if row is None or parse_iso(row["checked_at"]) < cutoff:
            todo.append(s)
    users = {u["id"]: u for u in twitch.users([s.user_id for s in todo])} if todo else {}
    sent = 0
    for s in todo:
        pid, msg = None, ""
        if sent < MAX_PROPOSALS:
            desc = (users.get(s.user_id) or {}).get("description") or ""
            pid, msg = propose(conn, cfg, "twitch", s.login, s.display_name, s.language, desc,
                               f"https://www.twitch.tv/{s.login}/about")
        elif detect((users.get(s.user_id) or {}).get("description")):
            continue  # Fund, aber Limit erreicht: beim nächsten Durchlauf
        conn.execute("INSERT INTO policy_checks (platform, login, checked_at, permission_id) VALUES ('twitch', ?, ?, ?) "
                     "ON CONFLICT(platform, login) DO UPDATE SET checked_at = excluded.checked_at, "
                     "permission_id = COALESCE(excluded.permission_id, permission_id)", (s.login, iso(utcnow()), pid))
        if pid:
            sent += 1
            await notify(msg, [("Übernehmen", f"confirm:perm:{pid}"), ("Verwerfen", f"discard:perm:{pid}")])
    return sent


def make_handlers(conn: sqlite3.Connection, cfg: Config, notify, http: httpx.Client) -> dict[str, jobs.Handler]:
    from clips.discovery.twitch import TwitchClient

    async def handler(payload: dict) -> None:
        jobs.ensure_scheduled(conn, SCAN_JOB, utcnow() + SCAN_EVERY)
        if secret("TWITCH_CLIENT_ID") and secret("TWITCH_CLIENT_SECRET"):
            await scan(conn, cfg, TwitchClient(secret("TWITCH_CLIENT_ID"), secret("TWITCH_CLIENT_SECRET"), http), notify)

    return {SCAN_JOB: handler}


def schedule(conn: sqlite3.Connection) -> None:
    jobs.ensure_scheduled(conn, SCAN_JOB, utcnow() + timedelta(minutes=2))
