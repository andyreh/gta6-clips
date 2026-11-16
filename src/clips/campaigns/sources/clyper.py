"""clyper.io: Verzeichnis der Clipping-Programme je Creator (now | ended | none)."""

from __future__ import annotations

import re

import httpx

from clips.campaigns.sources import Listing
from clips.campaigns.sources.nextflight import flight_text, iter_objects

SOURCE = "clyper"
BASE = "https://www.clyper.io"
URL = f"{BASE}/clipping-programs"

_LDJSON = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)


def _names(html: str, flight: str) -> dict[str, str]:
    """Slug → Anzeigename aus den ItemList-Daten der Seite."""
    names: dict[str, str] = {}
    blobs = _LDJSON.findall(html) + [flight]
    for blob in blobs:
        for m in re.finditer(r'"name":"([^"]+)","url":"https://www\.clyper\.io/clipping-programs/([a-z0-9\-]+)"', blob):
            names.setdefault(m.group(2), m.group(1))
    return names


def parse(html: str) -> list[Listing]:
    flight = flight_text(html)
    names = _names(html, flight)
    out: dict[str, Listing] = {}
    for groups in iter_objects(flight, '"groups":['):
        if not isinstance(groups, list):
            continue
        for g in groups:
            if not isinstance(g, dict) or g.get("id") not in ("now", "ended", "none"):
                continue
            for item in g.get("items") or []:
                slug = item.get("slug") if isinstance(item, dict) else None
                if not slug or slug in out:
                    continue
                out[slug] = Listing(
                    source=SOURCE,
                    external_id=slug,
                    title=names.get(slug, slug.replace("-", " ").title()),
                    url=f"{URL}/{slug}",
                    pay_model=None,
                    state=g["id"],
                    raw={"group": g["id"], "kind": item.get("kind")},
                )
    return list(out.values())


def fetch(client: httpx.Client) -> list[Listing]:
    resp = client.get(URL)
    resp.raise_for_status()
    return parse(resp.text)
