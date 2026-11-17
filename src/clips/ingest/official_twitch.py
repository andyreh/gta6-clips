"""Offizieller Twitch-Weg (Gleis B, deutsche Streamer mit direkter Zustimmung).

Ablauf: Der Streamer trägt Andys Twitch-Account als Editor ein. Andy verbindet seinen Account
einmal per OAuth (`clips twitch connect`). Dann erzeugt die Pipeline Clips über „Create Clip From VOD“
(bzw. „Create Clip“ live) und lädt sie über „Get Clips Download“ herunter – auch im Hochformat.
Scopes: `clips:edit`, `editor:manage:clips` (Editor) und `channel:manage:clips` (eigener Kanal).
"""

from __future__ import annotations

import secrets
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from clips.core.config import Config
from clips.discovery import ApiError
from clips.ingest import tokens

AUTH_URL = "https://id.twitch.tv/oauth2/authorize"
TOKEN_URL = "https://id.twitch.tv/oauth2/token"
VALIDATE_URL = "https://id.twitch.tv/oauth2/validate"
API = "https://api.twitch.tv/helix"
REDIRECT = "http://localhost:8765/oauth/twitch/callback"
SCOPES = ["clips:edit", "editor:manage:clips", "channel:manage:clips"]
TOKEN_REF = "twitch-editor"
MAX_CLIP_S = 60


class NotEditor(ApiError):
    pass


# ---------------------------------------------------------------- OAuth (einmalig, lokal)


def authorize_url(client_id: str, state: str) -> str:
    return AUTH_URL + "?" + urlencode({
        "response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT,
        "scope": " ".join(SCOPES), "state": state, "force_verify": "true",
    })


def exchange_code(http: httpx.Client, client_id: str, client_secret: str, code: str) -> dict:
    r = http.post(TOKEN_URL, data={
        "client_id": client_id, "client_secret": client_secret, "code": code,
        "grant_type": "authorization_code", "redirect_uri": REDIRECT,
    })
    if r.status_code != 200:
        raise ApiError(f"Twitch-Code-Tausch: HTTP {r.status_code}")
    return r.json()


def validate(http: httpx.Client, access_token: str) -> dict:
    r = http.get(VALIDATE_URL, headers={"Authorization": f"OAuth {access_token}"})
    if r.status_code != 200:
        raise ApiError(f"Twitch-Token ungültig: HTTP {r.status_code}")
    return r.json()


def connect_interactive(cfg: Config, http: httpx.Client, client_id: str, client_secret: str, timeout: int = 300,
                        open_browser: bool = True, show_url=print) -> dict:
    """Öffnet den Browser, wartet auf die Rückleitung nach localhost:8765 und speichert das Token."""
    state = secrets.token_urlsafe(24)
    result: dict = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            u = urlparse(self.path)
            q = parse_qs(u.query)
            ok = u.path == "/oauth/twitch/callback" and q.get("state", [""])[0] == state and "code" in q
            if ok:
                result["code"] = q["code"][0]
            elif "error" in q:
                result["error"] = q.get("error_description", q["error"])[0]
            self.send_response(200 if ok else 400)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            msg = "Verbunden. Du kannst dieses Fenster schließen." if ok else "Das hat nicht geklappt."
            self.wfile.write(f"<html><body style='font-family:sans-serif'><h2>{msg}</h2></body></html>".encode())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 8765), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = authorize_url(client_id, state)
        if open_browser:
            webbrowser.open(url)
        else:
            show_url(url)
        deadline = time.time() + timeout
        while not result and time.time() < deadline:
            time.sleep(0.3)
    finally:
        server.shutdown()
    if "code" not in result:
        raise ApiError(result.get("error") or "Keine Rückmeldung von Twitch (Zeit abgelaufen)")
    tok = exchange_code(http, client_id, client_secret, result["code"])
    info = validate(http, tok["access_token"])
    data = {"access_token": tok["access_token"], "refresh_token": tok.get("refresh_token"),
            "user_id": info["user_id"], "login": info["login"], "scopes": info.get("scopes", [])}
    tokens.save(cfg, TOKEN_REF, data)
    return data


# ---------------------------------------------------------------- Clips holen


class EditorClient:
    def __init__(self, cfg: Config, http: httpx.Client, client_id: str, client_secret: str, token_ref: str = TOKEN_REF):
        self.cfg, self.http = cfg, http
        self.client_id, self.client_secret = client_id, client_secret
        self.ref = token_ref
        data = tokens.load(cfg, token_ref)
        if not data:
            raise ApiError("Twitch-Account nicht verbunden: ./clips twitch connect")
        self.data = data

    @property
    def user_id(self) -> str:
        return self.data["user_id"]

    def _refresh(self) -> None:
        if not self.data.get("refresh_token"):
            raise ApiError("Twitch-Token abgelaufen, bitte neu verbinden")
        r = self.http.post(TOKEN_URL, data={
            "grant_type": "refresh_token", "refresh_token": self.data["refresh_token"],
            "client_id": self.client_id, "client_secret": self.client_secret,
        })
        if r.status_code != 200:
            raise ApiError(f"Twitch-Token erneuern: HTTP {r.status_code}")
        tok = r.json()
        self.data.update(access_token=tok["access_token"], refresh_token=tok.get("refresh_token", self.data["refresh_token"]))
        tokens.save(self.cfg, self.ref, self.data)

    def _call(self, method: str, path: str, params: list[tuple[str, str]]) -> httpx.Response:
        for attempt in (1, 2):
            r = self.http.request(method, f"{API}{path}", params=params, headers={
                "Client-Id": self.client_id, "Authorization": f"Bearer {self.data['access_token']}"})
            if r.status_code == 401 and attempt == 1 and "invalid" in r.text.lower():
                self._refresh()
                continue
            return r
        return r

    def _json(self, method: str, path: str, params: list[tuple[str, str]]) -> dict:
        r = self._call(method, path, params)
        if r.status_code in (401, 403):
            raise NotEditor(f"Twitch {path}: HTTP {r.status_code} (Editor-Rolle fehlt?)")
        if r.status_code not in (200, 202):
            raise ApiError(f"Twitch {path}: HTTP {r.status_code}")
        return r.json()

    def current_vod(self, broadcaster_id: str, stream_started: datetime) -> tuple[str, datetime] | None:
        data = self._json("GET", "/videos", [("user_id", broadcaster_id), ("type", "archive"), ("first", "1")]).get("data") or []
        if not data:
            return None
        created = datetime.fromisoformat(data[0]["created_at"].replace("Z", "+00:00"))
        if abs((created - stream_started).total_seconds()) > 900:
            return None  # VOD gehört nicht zum laufenden Stream (VODs evtl. abgeschaltet)
        return data[0]["id"], created

    def clip_from_vod(self, broadcaster_id: str, vod_id: str, vod_offset_end: int, duration: float, title: str) -> str:
        body = self._json("POST", "/videos/clips", [
            ("editor_id", self.user_id), ("broadcaster_id", broadcaster_id), ("vod_id", vod_id),
            ("vod_offset", str(vod_offset_end)), ("duration", f"{min(duration, MAX_CLIP_S):.1f}"), ("title", title[:100]),
        ])
        return body["data"][0]["id"]

    def create_live_clip(self, broadcaster_id: str, duration: float, title: str) -> str:
        body = self._json("POST", "/clips", [
            ("broadcaster_id", broadcaster_id), ("duration", f"{min(duration, MAX_CLIP_S):.1f}"), ("title", title[:100])])
        return body["data"][0]["id"]

    def wait_clip(self, clip_id: str, timeout: float = 60, poll: float = 3) -> dict:
        deadline = time.time() + timeout
        while time.time() < deadline:
            data = self._json("GET", "/clips", [("id", clip_id)]).get("data") or []
            if data:
                return data[0]
            time.sleep(poll)
        raise ApiError(f"Clip {clip_id} nach {timeout:.0f} s nicht verfügbar")

    def download_urls(self, broadcaster_id: str, clip_id: str) -> dict:
        data = self._json("GET", "/clips/downloads", [
            ("editor_id", self.user_id), ("broadcaster_id", broadcaster_id), ("clip_id", clip_id)]).get("data") or []
        if not data:
            raise ApiError("keine Download-URL")
        return data[0]

    def is_editor(self, broadcaster_id: str) -> bool | None:
        """True/False, wenn prüfbar; None, wenn der Kanal noch keine Clips hat."""
        r = self._call("GET", "/clips", [("broadcaster_id", broadcaster_id), ("first", "1")])
        clips = r.json().get("data") if r.status_code == 200 else None
        if not clips:
            return None
        try:
            self.download_urls(broadcaster_id, clips[0]["id"])
            return True
        except NotEditor:
            return False

    def download(self, url: str, out: Path) -> Path:
        out.parent.mkdir(parents=True, exist_ok=True)
        with self.http.stream("GET", url) as r:
            if r.status_code != 200:
                raise ApiError(f"Download: HTTP {r.status_code}")
            with open(out, "wb") as fh:
                for chunk in r.iter_bytes():
                    fh.write(chunk)
        return out

    def fetch_moment(
        self, broadcaster_id: str, stream_started: datetime, start: datetime, end: datetime, out_dir: Path, title: str
    ) -> dict[str, Path]:
        """Holt [start, end] (max. 60 s) als offiziellen Clip; gibt {'landscape': Pfad, 'portrait': Pfad?} zurück."""
        duration = min((end - start).total_seconds(), MAX_CLIP_S)
        vod = self.current_vod(broadcaster_id, stream_started)
        if vod:
            vod_id, created = vod
            clip_id = self.clip_from_vod(broadcaster_id, vod_id, int((end - created).total_seconds()), duration, title)
        else:
            clip_id = self.create_live_clip(broadcaster_id, duration, title)  # nur für die letzten Sekunden
        self.wait_clip(clip_id)
        urls = self.download_urls(broadcaster_id, clip_id)
        out: dict[str, Path] = {}
        for kind in ("landscape", "portrait"):
            url = urls.get(f"{kind}_download_url")
            if url:
                out[kind] = self.download(url, out_dir / f"{clip_id}-{kind}.mp4")
        if "landscape" not in out:
            raise ApiError("Clip ohne Querformat-Download")
        out["clip_id"] = Path(clip_id)
        return out
