"""Kampagnen-Quellen. Jede Quelle liefert eine Liste von `Listing`.

Abruf nur öffentlicher HTML-Seiten, die robots.txt erlaubt (siehe docs/DECISIONS.md V7),
keine /api/-Pfade, kein Login, höchstens alle 30 Minuten.
"""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import BaseModel, Field

USER_AGENT = "gta6-clips-monitor/0.1 (personal campaign alerts; polls every 30 min)"


class Listing(BaseModel):
    source: str
    external_id: str
    title: str
    url: str
    brand: str | None = None
    description: str = ""
    pay_model: str | None = None  # cpm | pool | flat | none
    rate_per_1k_usd: float | None = None
    pool_usd: float | None = None
    budget_left_usd: float | None = None
    platforms: list[str] = Field(default_factory=list)
    state: str | None = None  # quellenspezifisch, z. B. clyper: now | ended | none
    raw: dict[str, Any] = Field(default_factory=dict)


def http_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
        timeout=30,
        follow_redirects=True,
        transport=transport,
    )
