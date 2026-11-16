"""Kick Public API (offiziell): App-Token, Kategorien, Livestreams (v2)."""

from __future__ import annotations

import time
from datetime import UTC, datetime

import httpx

from clips.discovery import ApiError, LiveStream

TOKEN_URL = "https://id.kick.com/oauth/token"
API = "https://api.kick.com/public"


class KickClient:
    def __init__(self, client_id: str, client_secret: str, http: httpx.Client):
        self.client_id = client_id
        self.client_secret = client_secret
        self.http = http
        self._token: str | None = None
        self._expires = 0.0

    def _auth(self) -> dict[str, str]:
        if not self._token or time.time() > self._expires - 60:
            r = self.http.post(TOKEN_URL, data={
                "grant_type": "client_credentials", "client_id": self.client_id, "client_secret": self.client_secret,
            })
            if r.status_code != 200:
                raise ApiError(f"Kick-Token: HTTP {r.status_code}")
            body = r.json()
            self._token = body["access_token"]
            try:
                ttl = float(body.get("expires_in") or 3600)
            except (TypeError, ValueError):
                ttl = 3600
            self._expires = time.time() + ttl
        return {"Authorization": f"Bearer {self._token}", "Accept": "application/json"}

    def get(self, path: str, params: list[tuple[str, str]]) -> dict:
        for attempt in (1, 2):
            r = self.http.get(f"{API}{path}", params=params, headers=self._auth())
            if r.status_code == 401 and attempt == 1:
                self._token = None
                continue
            if r.status_code != 200:
                raise ApiError(f"Kick {path}: HTTP {r.status_code}")
            return r.json()
        raise ApiError(f"Kick {path}: nicht autorisiert")

    def category_ids(self, names: list[str]) -> list[int]:
        """Namenstreffer über /v2/categories?name= (Kick hängt teils „ (GTA)“ an, z. B. „Grand Theft Auto VI (GTA)“)."""
        wanted = {n.lower() for n in names}

        def match(cat: str) -> bool:
            cat = cat.lower()
            return cat in wanted or any(cat.startswith(n + " (") for n in wanted)

        ids: list[int] = []
        for name in names:
            for c in self.get("/v2/categories", [("name", name), ("limit", "100")]).get("data") or []:
                if match(c.get("name", "")) and c["id"] not in ids:
                    ids.append(int(c["id"]))
        return ids

    def livestreams(
        self, category_ids: list[int], languages: list[str] | None = None, max_pages: int = 5
    ) -> list[LiveStream]:
        if not category_ids:
            return []
        base = [("limit", "1000")] + [("category_id", str(c)) for c in category_ids[:25]]
        base += [("language_code", lang) for lang in languages or []]
        out: list[LiveStream] = []
        cursor = None
        for _ in range(max_pages):
            body = self.get("/v2/livestreams", base + ([("cursor", cursor)] if cursor else []))
            out += [_to_stream(s) for s in body.get("data") or []]
            cursor = (body.get("pagination") or {}).get("next_cursor")
            if not cursor:
                break
        return out


def _parse_time(value: str | None) -> datetime:
    if not value:
        return datetime.now(UTC)
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _to_stream(s: dict) -> LiveStream:
    user = s.get("broadcaster_user") or {}
    slug = ((s.get("channel") or {}).get("slug") or user.get("username") or "").lower()
    return LiveStream(
        platform="kick",
        stream_id=str(s["id"]),
        user_id=str(user.get("id", "")),
        login=slug,
        display_name=user.get("username") or slug,
        title=s.get("title") or "",
        viewer_count=int(s.get("viewer_count") or 0),
        language=s.get("language_code"),
        started_at=_parse_time(s.get("started_at")),
        game=(s.get("category") or {}).get("name"),
    )
