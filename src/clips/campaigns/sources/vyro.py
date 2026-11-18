"""Vyro (Clipping-Börse von Beast Industries): öffentliche Kampagnenliste vyro.com/campaigns.

robots.txt (18.11.2026): alles erlaubt außer /admin; die Seite bettet die erste Seite der Kampagnen als
`"initialPage":{"data":[…]}` in die Next.js-Daten ein (Name, CPM, Budget, Zielplattformen, Sprachen).
"""

from __future__ import annotations

import httpx

from clips.campaigns.sources import Listing
from clips.campaigns.sources.nextflight import flight_text, iter_objects

SOURCE = "vyro"
BASE = "https://vyro.com"
URL = f"{BASE}/campaigns"


def parse(html: str) -> list[Listing]:
    out: dict[str, Listing] = {}
    for data in iter_objects(flight_text(html), '"initialPage":{"data":['):
        if not isinstance(data, list):
            continue
        for c in data:
            if not isinstance(c, dict) or not c.get("slug") or not c.get("name") or c.get("visibility") != "public":
                continue
            pay = c.get("payoutModel") or {}
            budget = c.get("budget") or {}
            targeting = c.get("targeting") or {}
            cpm = str(pay.get("model", "")).lower() == "cpm"
            out[c["slug"]] = Listing(
                source=SOURCE,
                external_id=c["slug"],
                title=c["name"],
                url=f"{URL}/{c['slug']}",
                brand=(c.get("workspace") or {}).get("name"),
                pay_model="cpm" if cpm else None,
                rate_per_1k_usd=float(pay["payRate"]) if cpm and isinstance(pay.get("payRate"), int | float) else None,
                pool_usd=budget.get("value"),
                budget_left_usd=budget.get("remaining"),
                platforms=[p for p in targeting.get("platforms") or [] if isinstance(p, str)],
                state=(c.get("status") or {}).get("id"),
                raw={"languages": targeting.get("languages"), "type": c.get("type"),
                     "disclosure": ((c.get("requirements") or {}).get("text") or {}).get("ftcDisclosureHashtags")},
            )
    return list(out.values())


def fetch(client: httpx.Client) -> list[Listing]:
    resp = client.get(URL)
    resp.raise_for_status()
    return parse(resp.text)
