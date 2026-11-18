"""Zernio-Adapter (V1): Konten, Medien-Upload (presign → PUT), Post erstellen, Status, TikTok-Creator-Info.

Basis `https://zernio.com/api/v1`, Auth `Authorization: Bearer sk_…`. Posts gehen mit `publishNow`
raus – geplant wird lokal, damit `/stop` jeden noch nicht gesendeten Post sicher anhält.
"""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Any

import httpx

BASE = "https://zernio.com/api/v1"


class ZernioError(RuntimeError):
    def __init__(self, status: int, body: Any):
        self.status, self.body = status, body
        msg = body.get("error") if isinstance(body, dict) else str(body)
        code = body.get("code") if isinstance(body, dict) else None
        super().__init__(f"Zernio HTTP {status}{f' [{code}]' if code else ''}: {msg}")

    @property
    def code(self) -> str | None:
        return self.body.get("code") if isinstance(self.body, dict) else None


class ZernioClient:
    def __init__(self, api_key: str, http: httpx.Client):
        self.http = http
        self.headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    def _req(self, method: str, path: str, ok: tuple[int, ...] = (200, 201), **kw) -> tuple[int, Any]:
        r = self.http.request(method, f"{BASE}{path}", headers={**self.headers, **kw.pop("headers", {})}, timeout=120, **kw)
        try:
            body = r.json()
        except ValueError:
            body = r.text
        if r.status_code not in ok:
            raise ZernioError(r.status_code, body)
        return r.status_code, body

    def accounts(self) -> list[dict]:
        _, body = self._req("GET", "/accounts", params={"status": "connected", "limit": "100"})
        return body.get("accounts", [])

    def accounts_health(self) -> list[dict]:
        _, body = self._req("GET", "/accounts/health")
        return body.get("accounts", body if isinstance(body, list) else [])

    def profiles(self) -> list[dict]:
        _, body = self._req("GET", "/profiles")
        return body.get("profiles", body if isinstance(body, list) else [])

    def tiktok_privacy_levels(self, account_id: str) -> list[str]:
        _, body = self._req("GET", f"/accounts/{account_id}/tiktok/creator-info", params={"mediaType": "video"})
        info = body.get("creatorInfo", body) if isinstance(body, dict) else {}
        levels = info.get("privacy_level_options") or info.get("privacyLevelOptions") or []
        return [lv if isinstance(lv, str) else lv.get("value") for lv in levels]

    def tiktok_commercial_music(self, account_id: str, country: str | None = None) -> list[dict]:
        """Die 100 aktuell beliebtesten Titel der Commercial Music Library (nur TikTok-for-Business-Verbindung)."""
        _, body = self._req("GET", f"/accounts/{account_id}/tiktok/commercial-music",
                            params={"countryCode": country} if country else None)
        return body.get("tracks", []) if isinstance(body, dict) else []

    def upload(self, path: Path) -> str:
        ctype = mimetypes.guess_type(path.name)[0] or "video/mp4"
        _, pre = self._req("POST", "/media/presign",
                           json={"filename": path.name, "contentType": ctype, "size": path.stat().st_size})
        with open(path, "rb") as fh:
            r = self.http.put(pre["uploadUrl"], content=fh.read(), headers={"Content-Type": ctype}, timeout=600)
        if r.status_code not in (200, 201):
            raise ZernioError(r.status_code, r.text[:200])
        return pre["publicUrl"]

    def create_post(self, body: dict, idempotency_key: str) -> tuple[int, dict]:
        return self._req("POST", "/posts", ok=(200, 201, 207), json=body, headers={"Idempotency-Key": idempotency_key})

    def get_post(self, post_id: str) -> dict:
        _, body = self._req("GET", f"/posts/{post_id}")
        return body.get("post", body)
