"""Kampagnen-Monitor (M2, kritischer Pfad).

Prüft alle 30 Minuten die Quellen, speichert jede Kampagne in `campaigns` (Status `seen`) und
meldet Treffer (GTA-Schlüsselwörter oder Streamer aus dem Register) per Telegram mit den
Knöpfen „Beigetreten“ / „Ignorieren“. Beitreten und Bestätigen bleiben Andys Handarbeit.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import sqlite3
from collections.abc import Awaitable, Callable
from datetime import timedelta

import httpx

from clips.campaigns.sources import Listing, clyper, content_rewards, http_client, ssemble, vyro
from clips.core import jobs
from clips.core.audit import audit
from clips.core.db import iso, utcnow

log = logging.getLogger(__name__)

JOB_KIND = "campaigns.poll"
INTERVAL = timedelta(minutes=30)
KEYWORDS = re.compile(r"\b(gta\s*(?:6|vi)|grand\s+theft\s+auto|gta)\b", re.I)  # nur GTA (Andy, 18.11.: Fokus allein auf GTA 6)

# Andy, 19.11.: neue Kampagne dieser Streamer sofort und hervorgehoben melden (Speed streamt live auf YouTube, die
# Expedia-Kampagne deckt nur den Stream vom 06.11.). Prüfen, ob die neue Kampagne Livestreams erlaubt.
WATCH = {"IShowSpeed"}

Notify = Callable[[str, list[tuple[str, str]]], Awaitable[None]]
SOURCES = {content_rewards.SOURCE: content_rewards.fetch, clyper.SOURCE: clyper.fetch, vyro.SOURCE: vyro.fetch,
           ssemble.SOURCE: ssemble.fetch}


# ---------------------------------------------------------------- Treffer


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def streamer_names(conn: sqlite3.Connection) -> dict[str, str]:
    """Normalisierter Name → Anzeigename, aus display_name und login (mind. 4 Zeichen)."""
    names: dict[str, str] = {}
    for s in conn.execute("SELECT display_name, login FROM streamers"):
        for n in (s["display_name"], s["login"]):
            if n and len(_key(n)) >= 4:
                names[_key(n)] = s["display_name"]
    return names


def match_reason(listing: Listing, names: dict[str, str]) -> str | None:
    text = " ".join(filter(None, [listing.title, listing.brand, listing.description]))
    reasons = []
    if m := KEYWORDS.search(text):
        reasons.append(f"Stichwort „{m.group(0)}“")
    words = {_key(w) for w in re.findall(r"[\w'\-]+", text)}
    words |= {_key(a + b) for a, b in zip(text.split(), text.split()[1:])}  # „Kai Cenat“ → kaicenat
    words.add(_key(listing.external_id))
    hits = sorted({names[w] for w in words if w in names})
    if hits:
        reasons.append("Streamer " + ", ".join(hits))
    return " · ".join(reasons) or None


# ---------------------------------------------------------------- Speichern


def upsert(conn: sqlite3.Connection, listing: Listing, reason: str | None) -> tuple[sqlite3.Row, sqlite3.Row | None]:
    """Gibt (neue Zeile, alte Zeile oder None) zurück."""
    now = iso(utcnow())
    old = conn.execute(
        "SELECT * FROM campaigns WHERE source = ? AND external_id = ?", (listing.source, listing.external_id)
    ).fetchone()
    raw = json.dumps(listing.raw, ensure_ascii=False, default=str)
    platforms = json.dumps(listing.platforms)
    if old is None:
        conn.execute(
            "INSERT INTO campaigns (external_id, source, title, url, pay_model, rate_per_1k_usd, pool_usd, "
            "budget_left_usd, status, raw_json, last_checked_at, first_seen_at, source_state, match_reason, "
            "brand, platforms) VALUES (?,?,?,?,?,?,?,?,'seen',?,?,?,?,?,?,?)",
            (listing.external_id, listing.source, listing.title, listing.url, listing.pay_model,
             listing.rate_per_1k_usd, listing.pool_usd, listing.budget_left_usd, raw, now, now,
             listing.state, reason, listing.brand, platforms),
        )
    else:
        conn.execute(
            "UPDATE campaigns SET title = ?, url = ?, pay_model = COALESCE(?, pay_model), "
            "rate_per_1k_usd = COALESCE(?, rate_per_1k_usd), pool_usd = COALESCE(?, pool_usd), "
            "budget_left_usd = ?, raw_json = ?, last_checked_at = ?, source_state = ?, match_reason = ?, "
            "brand = ?, platforms = ? WHERE id = ?",
            (listing.title, listing.url, listing.pay_model, listing.rate_per_1k_usd, listing.pool_usd,
             listing.budget_left_usd, raw, now, listing.state, reason, listing.brand, platforms, old["id"]),
        )
    new = conn.execute(
        "SELECT * FROM campaigns WHERE source = ? AND external_id = ?", (listing.source, listing.external_id)
    ).fetchone()
    return new, old


def _money(v: float | None) -> str:
    return "?" if v is None else f"{v:,.0f} $".replace(",", ".")


def alert_text(row: sqlite3.Row, listing: Listing) -> str:
    lines = [f"Kampagnen-Treffer ({listing.source}): {listing.title}"]
    if watched := sorted(n for n in WATCH if n in (row["match_reason"] or "")):
        lines.insert(0, f"🚨 Neue {', '.join(watched)}-Kampagne! Bitte prüfen, ob sie Livestreams erlaubt.")
    details = []
    if listing.brand:
        details.append(f"Betreiber {listing.brand}")
    if listing.rate_per_1k_usd is not None:
        details.append(f"{listing.rate_per_1k_usd:.2f} $ je 1.000 Views")
    if listing.budget_left_usd is not None:
        total = listing.raw.get("budgetTotalRaw")
        details.append(f"Budget übrig {_money(listing.budget_left_usd)}" + (f" von {_money(total)}" if total else ""))
    if listing.platforms:
        details.append("Plattformen " + ", ".join(listing.platforms))
    if listing.state:
        states = {"now": "Programm läuft", "active": "Programm läuft", "ended": "Programm beendet", "none": "kein Programm"}
        details.append(states.get(listing.state, f"Status {listing.state}"))
    if details:
        lines.append(" · ".join(details))
    lines.append(f"Treffer: {row['match_reason']}")
    if listing.description:
        lines.append(listing.description[:400])
    lines.append(f"Link: {listing.url}")
    lines.append(f"Kampagne #{row['id']} – nach dem Beitritt: ./clips campaigns join {row['id']}")
    return "\n".join(lines)


def buttons(campaign_id: int) -> list[tuple[str, str]]:
    return [("Beigetreten", f"join:camp:{campaign_id}"), ("Ignorieren", f"ignore:camp:{campaign_id}")]


# ---------------------------------------------------------------- Abruf


def fetch_all(client: httpx.Client) -> tuple[dict[str, list[Listing]], dict[str, str]]:
    results: dict[str, list[Listing]] = {}
    errors: dict[str, str] = {}
    for name, fetch in SOURCES.items():
        try:
            results[name] = fetch(client)
        except Exception as exc:  # eine kaputte Quelle stoppt nicht die anderen
            errors[name] = f"{type(exc).__name__}: {exc}"
    return results, errors


async def process(conn: sqlite3.Connection, results: dict[str, list[Listing]], notify: Notify) -> dict[str, int]:
    names = streamer_names(conn)
    stats = {"seen": 0, "new": 0, "alerts": 0, "exhausted": 0}
    for source, listings in results.items():
        first_run = conn.execute("SELECT 1 FROM campaigns WHERE source = ? LIMIT 1", (source,)).fetchone() is None
        baseline: list[str] = []
        for listing in listings:
            stats["seen"] += 1
            reason = match_reason(listing, names)
            row, old = upsert(conn, listing, reason)
            stats["new"] += old is None
            if row["status"] in ("joined", "active") and _exhausted(listing):
                conn.execute("UPDATE campaigns SET status = 'exhausted' WHERE id = ?", (row["id"],))
                audit(conn, "campaigns", "campaign.exhausted", f"campaign:{row['id']}", "exhausted")
                await notify(f"Kampagne #{row['id']} „{listing.title}“ ist erschöpft. Posting dafür gestoppt.", [])
                stats["exhausted"] += 1
                continue
            if not reason or row["status"] in ("rejected", "joined", "active", "ended", "exhausted"):
                continue
            if _exhausted(listing):
                continue  # kein Budget mehr: nicht melden
            if not _should_alert(listing, row, old):
                continue
            if first_run and source == clyper.SOURCE:
                baseline.append(listing.title)  # Erstabgleich: eine Sammelmeldung statt vieler
                conn.execute("UPDATE campaigns SET notified_at = ? WHERE id = ?", (iso(utcnow()), row["id"]))
                continue
            await notify(alert_text(row, listing), buttons(row["id"]))
            conn.execute("UPDATE campaigns SET notified_at = ? WHERE id = ?", (iso(utcnow()), row["id"]))
            audit(conn, "campaigns", "campaign.alert", f"campaign:{row['id']}", "alert", reason)
            stats["alerts"] += 1
        if baseline:
            await notify(
                "clyper.io – laufende Clipping-Programme von Streamern aus deinem Register:\n"
                + ", ".join(baseline)
                + "\nKünftig melde ich nur Änderungen (neues Programm oder Neustart).",
                [],
            )
            stats["alerts"] += 1
    return stats


def _exhausted(listing: Listing) -> bool:
    if listing.budget_left_usd is not None and listing.budget_left_usd <= 1:
        return True
    progress = listing.raw.get("progressPercentage")
    return isinstance(progress, int | float) and progress >= 100


def _should_alert(listing: Listing, row: sqlite3.Row, old: sqlite3.Row | None) -> bool:
    if listing.source == clyper.SOURCE:
        # nur, wenn ein Programm läuft und das neu ist (neu im Verzeichnis oder zurück auf „now“)
        return listing.state == "now" and (old is None or old["source_state"] != "now" or not old["notified_at"])
    return row["notified_at"] is None


GROUP_SEEDS, GROUP_FETCH_MAX = 6, 10


def expand_groups(conn: sqlite3.Connection, client: httpx.Client, results: dict[str, list[Listing]]) -> list[Listing]:
    """Content Rewards zeigt öffentlich nur eine Seite. Detailseiten nennen aber die Kampagnen derselben Gruppe; so
    finden wir weitere GTA-Kampagnen (z. B. YourRAGE, von Andy am 18.11. von Hand gefunden). Schonend: wenige Seiten je Lauf."""
    known = {r[0] for r in conn.execute("SELECT external_id FROM campaigns WHERE source = 'content_rewards'")}
    seen = {l.external_id for ls in results.values() for l in ls if l.source == content_rewards.SOURCE}
    seeds = [l.external_id for ls in results.values() for l in ls
             if l.source == content_rewards.SOURCE and KEYWORDS.search(l.title)]
    seeds += [r[0] for r in conn.execute(
        "SELECT external_id FROM campaigns WHERE source = 'content_rewards' AND status IN ('joined','active') "
        "ORDER BY last_checked_at")]
    found, todo, fetched = [], [], 0
    for cid in dict.fromkeys(seeds):
        if fetched >= GROUP_SEEDS:
            break
        try:
            _, related = content_rewards.fetch_detail(client, cid)
        except Exception:
            continue
        fetched += 1
        todo += [r for r in related if r not in known and r not in seen and r not in todo]
    for cid in todo[:GROUP_FETCH_MAX]:
        try:
            listing, _ = content_rewards.fetch_detail(client, cid)
        except Exception:
            continue
        if listing:
            found.append(listing)
    return found


async def poll(conn: sqlite3.Connection, notify: Notify, client: httpx.Client | None = None) -> dict[str, int]:
    own = client is None
    client = client or http_client()
    try:
        results, errors = await asyncio.to_thread(fetch_all, client)
        extra = await asyncio.to_thread(expand_groups, conn, client, results)
        if extra:
            results.setdefault("content_rewards_gruppen", []).extend(extra)
    finally:
        if own:
            client.close()
    stats = await process(conn, results, notify)
    for source, err in errors.items():
        log.warning("campaign_source_failed", extra={"source": source, "error": err})
        audit(conn, "campaigns", "campaign.source_error", source, "error", err)
    if errors and not results:
        raise RuntimeError("alle Kampagnen-Quellen fehlgeschlagen: " + "; ".join(errors.values()))
    audit(conn, "campaigns", "campaign.poll", "", "ok", details={**stats, "errors": list(errors)})
    return stats


def make_handler(conn: sqlite3.Connection, notify: Notify) -> jobs.Handler:
    async def handler(payload: dict) -> None:
        # nächste Runde zuerst einplanen, damit ein Fehler die Überwachung nicht beendet
        jobs.ensure_scheduled(conn, JOB_KIND, utcnow() + INTERVAL)
        await poll(conn, notify)

    return handler
