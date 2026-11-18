"""Twitch Helix (offiziell): App-Token, Spiel-ID, Get Streams."""

from __future__ import annotations

import time
from datetime import UTC, datetime

import httpx

from clips.discovery import ApiError, LiveStream

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
API = "https://api.twitch.tv/helix"


class TwitchClient:
    def __init__(self, client_id: str, client_secret: str, http: httpx.Client):
        self.client_id = client_id
        self.client_secret = client_secret
        self.http = http
        self._token: str | None = None
        self._expires = 0.0

    def _auth(self) -> dict[str, str]:
        if not self._token or time.time() > self._expires - 60:
            r = self.http.post(TOKEN_URL, data={
                "client_id": self.client_id, "client_secret": self.client_secret, "grant_type": "client_credentials",
            })
            if r.status_code != 200:
                raise ApiError(f"Twitch-Token: HTTP {r.status_code}")
            body = r.json()
            self._token = body["access_token"]
            self._expires = time.time() + float(body.get("expires_in", 3600))
        return {"Client-Id": self.client_id, "Authorization": f"Bearer {self._token}"}

    def get(self, path: str, params: list[tuple[str, str]]) -> dict:
        for attempt in (1, 2):
            r = self.http.get(f"{API}{path}", params=params, headers=self._auth())
            if r.status_code == 401 and attempt == 1:
                self._token = None  # Token abgelaufen → einmal neu holen
                continue
            if r.status_code != 200:
                raise ApiError(f"Twitch {path}: HTTP {r.status_code}")
            return r.json()
        raise ApiError(f"Twitch {path}: nicht autorisiert")

    def game_id(self, name: str) -> str | None:
        data = self.get("/games", [("name", name)]).get("data") or []
        return data[0]["id"] if data else None

    def streams(
        self,
        *,
        game_id: str | None = None,
        user_logins: list[str] | None = None,
        languages: list[str] | None = None,
        max_pages: int = 5,
        stop_below_viewers: int | None = None,
    ) -> list[LiveStream]:
        """Get Streams; Twitch sortiert nach Zuschauern absteigend."""
        base: list[tuple[str, str]] = [("first", "100")]
        if game_id:
            base.append(("game_id", game_id))
        base += [("user_login", u) for u in (user_logins or [])[:100]]
        base += [("language", lang) for lang in languages or []]
        out: list[LiveStream] = []
        cursor = None
        for _ in range(max_pages):
            body = self.get("/streams", base + ([("after", cursor)] if cursor else []))
            for s in body.get("data") or []:
                out.append(_to_stream(s))
            cursor = (body.get("pagination") or {}).get("cursor")
            if not cursor or (stop_below_viewers is not None and out and out[-1].viewer_count < stop_below_viewers):
                break
        return out


    def clips(self, game_id: str, started_at: datetime, first: int = 100) -> list[dict]:
        """Get Clips einer Kategorie ab `started_at`, nach Aufrufen absteigend (title, view_count, broadcaster_name,
        language, url, created_at)."""
        params = [("game_id", game_id), ("started_at", started_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")),
                  ("first", str(min(first, 100)))]
        return self.get("/clips", params).get("data") or []

    def users(self, user_ids: list[str]) -> list[dict]:
        """Get Users (bis 100 je Aufruf): login, display_name, description (Kanal-Beschreibung)."""
        out: list[dict] = []
        for i in range(0, len(user_ids), 100):
            out += self.get("/users", [("id", u) for u in user_ids[i:i + 100]]).get("data") or []
        return out


def _to_stream(s: dict) -> LiveStream:
    return LiveStream(
        platform="twitch",
        stream_id=str(s["id"]),
        user_id=str(s["user_id"]),
        login=s["user_login"].lower(),
        display_name=s.get("user_name") or s["user_login"],
        title=s.get("title") or "",
        viewer_count=int(s.get("viewer_count") or 0),
        language=s.get("language"),
        started_at=datetime.fromisoformat(s["started_at"].replace("Z", "+00:00")),
        game=s.get("game_name"),
    )
