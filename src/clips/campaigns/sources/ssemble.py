"""Ssemble Clip Rewards: öffentliche Kampagnenliste ssemble.com/clip-rewards (`"liveCampaigns":[…]` in den Next.js-Daten).

robots.txt (18.11.2026): alles erlaubt außer /api/ und /register. Die Liste enthält Ssembles eigene Kampagnen und
gespiegelte Whop-/Content-Rewards-Kampagnen; die gespiegelten laufen unter `content_rewards` (gleiche ID), damit es
keine Doppelten gibt und auch Kampagnen auftauchen, die nicht auf der ersten Content-Rewards-Seite stehen.
"""

from __future__ import annotations

import httpx

from clips.campaigns.sources import Listing, content_rewards
from clips.campaigns.sources.nextflight import flight_text, iter_objects, unescape_dollar

SOURCE = "ssemble"
URL = "https://www.ssemble.com/clip-rewards"


def _money(cents) -> float | None:
    return cents / 100 if isinstance(cents, int | float) else None


def parse(html: str) -> list[Listing]:
    out: dict[tuple[str, str], Listing] = {}
    for data in iter_objects(flight_text(html), '"liveCampaigns":['):
        if not isinstance(data, list):
            continue
        for c in data:
            if not isinstance(c, dict) or not c.get("externalId") or not c.get("title") or c.get("status") != "active":
                continue
            total, spent = _money(c.get("totalBudgetCents")), _money(c.get("budgetSpentCents"))
            left = total - (spent or 0) if total is not None else None
            pool = c.get("campaignType") == "pool"
            common = dict(title=unescape_dollar(c["title"]), brand=c.get("brand") or c.get("creatorName"),
                          pay_model="pool" if pool else "cpm",
                          rate_per_1k_usd=None if pool else _money(c.get("pricePerViewCents")),
                          pool_usd=total if pool else None, budget_left_usd=left,
                          platforms=[p for p in c.get("socialPlatforms") or [] if isinstance(p, str)],
                          raw={k: c.get(k) for k in ("category", "channelUrl", "captionLanguage", "clipperCountries",
                                                     "progressPercentage", "creatorsCount", "clipSource")})
            if c.get("source") == "whop":
                listing = Listing(source=content_rewards.SOURCE, external_id=c["externalId"],
                                  url=content_rewards.DETAIL_URL.format(id=c["externalId"]), **common)
            elif c.get("source") == "ssemble":
                listing = Listing(source=SOURCE, external_id=c["externalId"], url=URL, **common)
            else:
                continue
            out[(listing.source, listing.external_id)] = listing
    return list(out.values())


def fetch(client: httpx.Client) -> list[Listing]:
    resp = client.get(URL)
    resp.raise_for_status()
    return parse(resp.text)
