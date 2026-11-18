"""Freigegebene Karussells über Zernio posten: Instagram-Karussell und TikTok-Fotopost, nur auf Konten derselben Sprache.

Zernio-Doku (llms.txt, docs.zernio.com/posts/create-post, Stand Sept. 2026): Bilder als mehrere `mediaItems` mit
`type: "image"`; Instagram bis 20, TikTok bis 35 Bilder; YouTube nur mit Video. TikTok-Fotos: Titel höchstens
90 Zeichen ohne Hashtags, Text in `description`, Sichtbarkeit aus den creator_info-Optionen.

Musik (Andy, 18.11.: „stets passende Musik“): TikTok-Konten über die TikTok-for-Business-App bekommen einen Titel aus
der Commercial Music Library (`musicSoundInfo`, docs.zernio.com/platforms/tiktok/locations-music, Stand 18.11.2026).
Die Schnittstelle liefert nur die 100 Trend-Titel eines Landes, keine Suche – gewählt wird der beliebteste Titel aus
einem Genre, das zu GTA passt (Hip-Hop, Elektro, Latin …). Gibt es keinen, wählt TikTok selbst (`auto_add_music`).
Offizielle GTA-Songs gibt es dort nicht. Instagram-Karussells bekommen per Schnittstelle keine Musik.
"""

from __future__ import annotations

import re
import sqlite3
import uuid
from datetime import datetime, timedelta

import httpx

from clips.core import flags, jobs
from clips.core.audit import audit
from clips.core.config import Config, secret
from clips.core.db import iso, utcnow
from clips.carousel.review import slides
from clips.publish.pacing import _in_quiet
from clips.publish.zernio import ZernioClient, ZernioError

PUBLISH_JOB = "carousel.publish"
PLATFORMS = ("instagram", "tiktok")


def first_slot(cfg: Config, lang: str, now: datetime | None = None) -> datetime:
    t = now or utcnow()
    while _in_quiet(cfg, lang, t):
        t += timedelta(minutes=10)
    return t


MUSIC_COUNTRY = {"de": "DE", "en": "US"}
MUSIC_GENRES = ("hip_hop", "hip hop", "rap", "trap", "phonk", "electronic", "edm", "dance", "house", "synth",
                "latin", "reggaeton", "funk", "r&b")


def pick_track(tracks: list[dict]) -> dict | None:
    """Beliebtester Titel mit passendem Genre; Titel mit Ausschnitt (`clip`) bevorzugt, weil nur dessen Tonseite
    in Deutschland zuverlässig abspielbar ist (Zernio-Doku)."""
    def score(t: dict) -> tuple:
        genres = " ".join(t.get("genres") or []).lower()
        return (bool(t.get("clip")), any(g in genres for g in MUSIC_GENRES), -(t.get("rank") or 999))
    good = [t for t in tracks if (t.get("id") or (t.get("clip") or {}).get("id"))
            and "all" not in [g.lower() for g in t.get("genres") or []]]  # „ALL“ = Geräusche, keine Musik
    return max(good, key=score) if good else None


def music_id(track: dict | None) -> str | None:
    return ((track or {}).get("clip") or {}).get("id") or (track or {}).get("id")


def tiktok_title(caption: str) -> str:
    first = caption.strip().splitlines()[0]
    return re.sub(r"#\w+", "", first).strip()[:90]


def body(row: sqlite3.Row, account: sqlite3.Row, urls: list[str], levels: list[str] | None,
         track: dict | None = None) -> dict:
    data: dict = {}
    if account["platform"] == "tiktok":
        levels = levels or ["PUBLIC_TO_EVERYONE"]
        tt = {
            "privacy_level": "PUBLIC_TO_EVERYONE" if "PUBLIC_TO_EVERYONE" in levels else levels[0],
            "allow_comment": True, "content_preview_confirmed": True, "express_consent_given": True,
            "auto_add_music": music_id(track) is None, "photo_cover_index": 0,
            "title": tiktok_title(row["caption"]), "description": row["caption"][:4000],
        }
        if music_id(track):
            tt["musicSoundInfo"] = {"musicSoundId": music_id(track)}
        data["tiktokSettings"] = tt
    return {"content": row["caption"], "mediaItems": [{"type": "image", "url": u} for u in urls], "publishNow": True,
            "platforms": [{"platform": account["platform"], "accountId": account["zernio_account_id"],
                           "platformSpecificData": data}],
            "metadata": {"carousel_id": row["id"]}}


def _result(resp: dict) -> str:
    post = resp.get("post", resp)
    plat = (post.get("platforms") or [{}])[0]
    return plat.get("platformPostUrl") or plat.get("errorMessage") or plat.get("status") or post.get("status") or "angenommen"


async def publish(conn: sqlite3.Connection, cfg: Config, zc: ZernioClient, carousel_id: int, notify,
                  dry_run: bool = False) -> list[str]:
    row = conn.execute("SELECT * FROM carousels WHERE id = ?", (carousel_id,)).fetchone()
    if row is None or row["status"] != "approved":
        return []
    if not dry_run and not cfg.publish.live:
        await notify(f"Karussell #{carousel_id}: Testbetrieb, nicht gepostet.", [])
        return []
    if not dry_run and not flags.posting_allowed(conn):
        jobs.enqueue(conn, PUBLISH_JOB, {"carousel_id": carousel_id}, run_at=utcnow() + timedelta(minutes=5))
        return []
    accounts = conn.execute(
        f"SELECT * FROM accounts WHERE language = ? AND status = 'active' AND platform IN ({','.join('?' * len(PLATFORMS))}) "
        "ORDER BY id", (row["lang"], *PLATFORMS)).fetchall()
    if not accounts:
        if not dry_run:
            conn.execute("UPDATE carousels SET status = 'skipped' WHERE id = ?", (carousel_id,))
            audit(conn, "publish", "carousel.skip", f"carousel:{carousel_id}", "skipped", f"kein Konto ({row['lang']})")
        await notify(f"Karussell #{carousel_id} ({row['lang'].upper()}): kein {row['lang'].upper()}-Konto verbunden, "
                     "nicht gepostet.", [])
        return []
    urls = [zc.upload(p) for p in slides(row)]
    results, posted = [], False
    music: list[str] = []
    for acc in accounts:
        levels, track = None, None
        if acc["platform"] == "tiktok":
            try:
                levels = zc.tiktok_privacy_levels(acc["zernio_account_id"])
            except Exception:
                levels = None
            try:
                track = pick_track(zc.tiktok_commercial_music(acc["zernio_account_id"], MUSIC_COUNTRY.get(row["lang"])))
            except Exception:
                track = None  # z. B. keine Business-App-Verbindung: TikTok wählt selbst
            music.append(f"„{track.get('name')}“ von {track.get('artist')} (Commercial Music Library)" if track
                         else "von TikTok automatisch gewählt")
        b = body(row, acc, urls, levels, track)
        if dry_run:
            b["dryRun"] = True
        key = str(uuid.uuid5(uuid.NAMESPACE_URL, f"gta6-clips/carousel/{carousel_id}/account/{acc['id']}"))
        try:
            _code, resp = zc.create_post(b, key + ("-dry" if dry_run else ""))
        except ZernioError as exc:
            results.append(f"❌ NICHT GEPOSTET auf {acc['platform']} (@{acc['handle']}): {exc}")
            continue
        if dry_run:
            results.append(f"{acc['platform']}: Probelauf {resp}")
            continue
        posted = True
        name = {"tiktok": "TikTok", "instagram": "Instagram"}.get(acc["platform"], acc["platform"])
        results.append(f"✅ GEPOSTET auf {name} {row['lang'].upper()} (@{acc['handle']}): {_result(resp)}")
        audit(conn, "publish", "carousel.posted", f"carousel:{carousel_id}", "posted",
              f"{acc['platform']} {_result(resp)}"[:300])
    if posted:
        conn.execute("UPDATE carousels SET status = 'posted', posted_at = ? WHERE id = ?", (iso(utcnow()), carousel_id))
    if not dry_run:
        hint = (f"\n\nMusik TikTok: {music[0]}. Instagram-Karussells bekommen per Schnittstelle keine Musik."
                if posted and music else "")
        await notify(f"Karussell #{carousel_id} ({row['lang'].upper()}):\n" + "\n".join(results) + hint, [])
    return results


def make_handlers(conn: sqlite3.Connection, cfg: Config, notify, http: httpx.Client) -> dict[str, jobs.Handler]:
    async def handler(payload: dict) -> None:
        cid = int(payload["carousel_id"])
        row = conn.execute("SELECT lang FROM carousels WHERE id = ?", (cid,)).fetchone()
        if row is None:
            return
        slot = first_slot(cfg, row["lang"])
        if slot > utcnow() + timedelta(minutes=1):  # Ruhezeit der Zielsprache abwarten
            jobs.enqueue(conn, PUBLISH_JOB, payload, run_at=slot)
            return
        key = secret("ZERNIO_API_KEY")
        if not key:
            raise RuntimeError("ZERNIO_API_KEY fehlt in .env")
        await publish(conn, cfg, ZernioClient(key, http), cid, notify)

    return {PUBLISH_JOB: handler}
