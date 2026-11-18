"""Content Rewards: öffentliche Kampagnenliste (erste Seite, „trending“)."""

from __future__ import annotations

import json
import re

import httpx

from clips.campaigns.sources import Listing
from clips.campaigns.sources.nextflight import flight_text, iter_objects, unescape_dollar

SOURCE = "content_rewards"
URL = "https://contentrewards.com/campaigns"
DETAIL_URL = "https://contentrewards.com/c/campaigns/{id}"  # Detailseite mit „Join“


def parse(html: str) -> list[Listing]:
    seen: dict[str, Listing] = {}
    for obj in iter_objects(flight_text(html), '{"campaign":{'):
        c = obj.get("campaign") if isinstance(obj, dict) else None
        if not isinstance(c, dict) or not c.get("id") or not c.get("title"):
            continue
        pay_model = c.get("type") if c.get("type") in ("cpm", "pool", "flat") else None
        rate = c.get("payoutSortRaw") if pay_model == "cpm" else None
        seen[c["id"]] = Listing(
            source=SOURCE,
            external_id=c["id"],
            title=unescape_dollar(c["title"]),
            url=DETAIL_URL.format(id=c["id"]),
            brand=c.get("brand"),
            description=unescape_dollar(c.get("description") or ""),
            pay_model=pay_model,
            rate_per_1k_usd=float(rate) if isinstance(rate, int | float) else None,
            pool_usd=c.get("budgetTotalRaw") if pay_model == "pool" else None,
            budget_left_usd=c.get("availableBudgetRaw"),
            platforms=[p for p in c.get("platforms") or [] if isinstance(p, str)],
            raw={k: c.get(k) for k in (
                "brand", "budgetTotalRaw", "budgetSpentRaw", "availableBudgetRaw", "progressPercentage",
                "launchedAtMs", "requiresApplication", "isVerified", "organizationProfileHandle",
                "creatorCountRaw", "ratePer1kLabel", "category",
            )},
        )
    return list(seen.values())


def parse_detail(html: str, cid: str) -> tuple[Listing | None, list[str]]:
    """Detailseite: die Kampagne selbst und die IDs der Kampagnen derselben Gruppe (Reach bündelt so GTA-Kampagnen)."""
    t = flight_text(html)
    group = re.search(r'"campaignIds":\[([^\]]*)\]', t)
    related = re.findall(r'"([0-9a-f-]{36})"', group.group(1)) if group else []
    name = re.search(r'"name":"((?:[^"\\]|\\.)+)","organization"', t)
    if not name:
        return None, related
    desc = re.search(r'"description":"((?:[^"\\]|\\.)*)","feeSchedule"', t)
    kind = re.search(r'"type":"(pool|cpm|flat)"', t)
    return Listing(source=SOURCE, external_id=cid, title=unescape_dollar(json.loads(f'"{name.group(1)}"')),
                   url=DETAIL_URL.format(id=cid),
                   description=unescape_dollar(json.loads(f'"{desc.group(1)}"')) if desc else "",
                   pay_model=kind.group(1) if kind else None), related


def fetch_detail(client: httpx.Client, cid: str) -> tuple[Listing | None, list[str]]:
    resp = client.get(DETAIL_URL.format(id=cid))
    resp.raise_for_status()
    return parse_detail(resp.text, cid)


def fetch(client: httpx.Client) -> list[Listing]:
    resp = client.get(URL)
    resp.raise_for_status()
    return parse(resp.text)
