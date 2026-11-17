"""Öffentliche Detailseite einer Kampagne lesen (Content Rewards: strukturierte Daten; sonst Seitentext)."""

from __future__ import annotations

import html as html_lib
import json
import re
from typing import Any

import httpx

from clips.campaigns.sources import http_client
from clips.campaigns.sources.nextflight import flight_text, unescape_dollar

_DEC = json.JSONDecoder()


def _campaign_object(flight: str) -> dict | None:
    """Das Objekt mit `payoutModel` und `name` (Kampagnen-Stammdaten)."""
    i = flight.find('"payoutModel"')
    if i < 0:
        return None
    for start in [m.start() for m in re.finditer(r"\{", flight[:i])][::-1][:600]:
        try:
            obj, end = _DEC.raw_decode(flight, start)
        except ValueError:
            continue
        if end > i and isinstance(obj, dict) and "name" in obj and "description" in obj:
            return obj
    return None


def page_text(html: str, limit: int = 12000) -> str:
    txt = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S)
    txt = html_lib.unescape(re.sub(r"<[^>]+>", " ", txt))
    return re.sub(r"\s+", " ", txt).strip()[:limit]


def parse_content_rewards(html: str) -> dict[str, Any] | None:
    c = _campaign_object(flight_text(html))
    if not c:
        return None
    cfg = c.get("configuration") or {}
    payouts = {p["platform"]: {"rate_per_1k_usd": p.get("rate", 0) / 100, "min_payout_usd": p.get("minPayout", 0) / 100,
                               "max_payout_usd": p.get("maxPayout", 0) / 100}
               for p in cfg.get("payoutModel") or [] if isinstance(p, dict) and p.get("platform")}
    metrics = c.get("metrics") or {}
    budget = (cfg.get("budget") or 0) / 100
    return {
        "name": unescape_dollar(c.get("name", "")),
        "description": unescape_dollar(c.get("description", "")),
        "operator": (c.get("organization") or {}).get("name"),
        "status": c.get("status"),
        "type": cfg.get("type"),
        "platforms": sorted(payouts) or c.get("platforms") or [],
        "payouts": payouts,
        "budget_usd": budget,
        "budget_left_usd": round(budget - metrics.get("budgetSpentCents", 0) / 100, 2) if budget else None,
        "requires_application": bool(c.get("requiresApplication")),
        "launch_date": c.get("launchDate"),
        "hidden_until_join": c.get("briefCounts") or {},
    }


def fetch(url: str, client: httpx.Client | None = None) -> dict[str, Any]:
    """Gibt {'url', 'structured' (oder None), 'text'} zurück."""
    own = client is None
    client = client or http_client()
    try:
        r = client.get(url)
        r.raise_for_status()
        html = r.text
    finally:
        if own:
            client.close()
    structured = parse_content_rewards(html) if "contentrewards.com" in url else None
    return {"url": url, "structured": structured, "text": page_text(html)}
