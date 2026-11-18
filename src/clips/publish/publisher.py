"""Publisher (M9): freigegebener Clip → geplante Posts je Konto → Senden über Zernio → Link → Einreichung.

Sicherheitsnetze: Notbremse/Pause werden direkt vor dem Senden geprüft, die Rechte ebenfalls.
`publish.live = false` → YouTube privat, TikTok nur als Entwurf, Instagram wird übersprungen.
"""

from __future__ import annotations

import html as html_lib
import json
import re
import sqlite3
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from clips.core import flags, jobs
from clips.core.audit import audit
from clips.core.config import Config
from clips.core.db import iso, parse_iso, utcnow
from clips.editor.pipeline import permitted
from clips.publish import captions_text, pacing
from clips.publish.zernio import ZernioClient, ZernioError

SEND_JOB, RESOLVE_JOB, REMIND_JOB = "publish.send", "publish.resolve", "submission.remind"
Notify = Callable[[str, list[tuple[str, str]]], Awaitable[None]]
MEDIA_URL_MAX_AGE = timedelta(days=6)  # unbenutzte Uploads verfallen nach 7 Tagen


def _ctx(conn: sqlite3.Connection, clip_id: int):
    clip = conn.execute("SELECT * FROM clips WHERE id = ?", (clip_id,)).fetchone()
    cand = conn.execute("SELECT * FROM candidates WHERE id = ?", (clip["candidate_id"],)).fetchone()
    stream = conn.execute("SELECT * FROM streams WHERE id = ?", (cand["stream_id"],)).fetchone()
    streamer = conn.execute("SELECT * FROM streamers WHERE id = ?", (stream["streamer_id"],)).fetchone()
    return clip, cand, json.loads(cand["chief_json"]), stream, streamer


def plan(conn: sqlite3.Connection, cfg: Config, clip_id: int, now: datetime | None = None) -> list[int]:
    """Legt je erlaubter Zielplattform einen geplanten Post auf dem passenden Konto an."""
    clip, cand, chief, stream, streamer = _ctx(conn, clip_id)
    if not clip["approved_by"] or clip["gate_passed"] != 1:
        return []
    allowed = permitted(conn, cfg, stream, datetime.fromtimestamp(cand["t_start"], UTC))
    lang = clip["language"]
    created = []
    for platform in chief["_checked"]["targets"]:
        dec = allowed.get((platform, lang))
        if dec is None:
            continue
        if platform == "instagram" and not cfg.publish.live:
            audit(conn, "publish", "publish.skip", f"clip:{clip_id}", "skip", "Testbetrieb: Instagram kennt kein privates Posten")
            continue
        account = conn.execute(
            "SELECT * FROM accounts WHERE platform = ? AND language = ? AND status = 'active' ORDER BY id LIMIT 1",
            (platform, lang),
        ).fetchone()
        if account is None:
            audit(conn, "publish", "publish.skip", f"clip:{clip_id}", "skip", f"kein Konto {platform}/{lang}")
            continue
        key = str(uuid.uuid5(uuid.NAMESPACE_URL, f"gta6-clips/clip/{clip_id}/account/{account['id']}"))
        if conn.execute("SELECT 1 FROM posts WHERE idempotency_key = ?", (key,)).fetchone():
            continue
        rules = dec.rules
        label = platform_label(cfg, platform, account)
        tags = captions_text.hashtags(chief, rules)
        desc = captions_text.description(chief, rules, lang, rules.credit_text or streamer["credit_handle"] or
                                         f"@{streamer['login']}", stream["platform"].title(), label)
        slot = pacing.next_slot(conn, cfg, account, now)
        camp = conn.execute("SELECT c.starts_at FROM campaigns c JOIN permissions p ON p.campaign_id = c.id "
                            "WHERE p.id = ?", (dec.permission_id,)).fetchone()
        if camp and camp["starts_at"] and parse_iso(camp["starts_at"]) > slot:
            slot = parse_iso(camp["starts_at"])  # Kampagne noch nicht offen: erst ab Start posten (z. B. RUCKUS)
        pid = conn.execute(
            "INSERT INTO posts (clip_id, account_id, platform, title, description, hashtags, is_paid, scheduled_at, "
            "status, idempotency_key, live) VALUES (?,?,?,?,?,?,?,?,'scheduled',?,?)",
            (clip_id, account["id"], platform,
             captions_text.title(chief, lang, rules, 100 if platform == "youtube" else 90, label),
             desc, json.dumps(tags), int(rules.disclosure_required), iso(slot), key, int(cfg.publish.live)),
        ).lastrowid
        jobs.enqueue(conn, SEND_JOB, {"post_id": pid}, run_at=slot)
        audit(conn, "publish", "publish.plan", f"post:{pid}", "scheduled", iso(slot))
        created.append(pid)
    return created


def platform_label(cfg: Config, platform: str, account: sqlite3.Row) -> bool:
    """Zeigt die Plattform selbst den Werbehinweis? TikTok immer (`commercialContentType`), Instagram nur mit
    Facebook-Login-Verbindung (`paid_label_ok`), YouTube nicht (Zernio hat dafür kein Feld). Im Testbetrieb
    (TikTok-Entwurf) wird der Schalter nicht gesetzt, dann bleibt der Text-Hinweis."""
    if platform == "tiktok":
        return cfg.publish.live
    return platform == "instagram" and bool(account["paid_label_ok"])


def cover_ms(conn: sqlite3.Connection, clip_id: int) -> int:
    """Titelbild = der stärkste Moment (Spitze des Kandidaten) statt des ersten Bilds; mehr Klicks im Profil/Feed."""
    row = conn.execute("SELECT c.duration, ca.peak_t, ca.t_start, ca.chief_json FROM clips c "
                       "JOIN candidates ca ON ca.id = c.candidate_id WHERE c.id = ?", (clip_id,)).fetchone()
    try:
        start = json.loads(row["chief_json"])["_checked"]["start"]
        ms = int((row["peak_t"] - row["t_start"] - start) * 1000)
        return max(500, min(ms, int((row["duration"] or 1) * 1000) - 500))
    except (TypeError, KeyError, ValueError):
        return 1000


def build_body(cfg: Config, post: sqlite3.Row, account: sqlite3.Row, media_url: str,
               tiktok_levels: list[str] | None = None, cover: int | None = None) -> dict:
    tags = json.loads(post["hashtags"] or "[]")
    paid = bool(post["is_paid"])
    data: dict = {}
    body: dict = {"content": captions_text.caption(post["description"], tags),
                  "mediaItems": [{"url": media_url, "type": "video"}],
                  "publishNow": True, "metadata": {"post_id": post["id"], "clip_id": post["clip_id"]}}
    if post["platform"] == "tiktok":
        tt = {"allow_comment": True, "allow_duet": False, "allow_stitch": False,
              "content_preview_confirmed": True, "express_consent_given": True}
        if cover is not None:
            tt["video_cover_timestamp_ms"] = cover
        if cfg.publish.live:
            levels = tiktok_levels or ["PUBLIC_TO_EVERYONE"]
            tt["privacy_level"] = "PUBLIC_TO_EVERYONE" if "PUBLIC_TO_EVERYONE" in levels else levels[0]
            if paid:
                tt["commercialContentType"] = "brand_content"  # TikTok zeigt „Bezahlte Partnerschaft“
        else:
            tt["draft"] = True  # Testbetrieb: landet nur im Creator-Postfach
        data["tiktokSettings"] = tt
    elif post["platform"] == "youtube":
        data.update(title=post["title"][:100], visibility="public" if cfg.publish.live else "private",
                    madeForKids=False, containsSyntheticMedia=False)
        body["tags"] = [t.lstrip("#") for t in tags]
    elif post["platform"] == "instagram":
        data["shareToFeed"] = True
        if cover is not None:
            data["thumbOffset"] = cover
        if paid and account["paid_label_ok"]:
            data["isPaidPartnership"] = True  # nur mit Facebook-Login-Verbindung, sonst lehnt Instagram ab
    body["platforms"] = [{"platform": post["platform"], "accountId": account["zernio_account_id"],
                          "platformSpecificData": data}]
    return body


def _media_url(conn: sqlite3.Connection, zc: ZernioClient, clip: sqlite3.Row) -> str:
    if clip["media_url"] and clip["media_url_at"] and utcnow() - parse_iso(clip["media_url_at"]) < MEDIA_URL_MAX_AGE:
        return clip["media_url"]
    url = zc.upload(Path(clip["file_path"]))
    conn.execute("UPDATE clips SET media_url = ?, media_url_at = ? WHERE id = ?", (url, iso(utcnow()), clip["id"]))
    return url


async def send(conn: sqlite3.Connection, cfg: Config, zc: ZernioClient, post_id: int, notify: Notify,
               html: Notify | None = None) -> str:
    post = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    if post is None or post["status"] != "scheduled":
        return "skip"
    if not flags.posting_allowed(conn):
        jobs.enqueue(conn, SEND_JOB, {"post_id": post_id}, run_at=utcnow() + timedelta(minutes=5))
        return "held"
    clip, cand, chief, stream, streamer = _ctx(conn, post["clip_id"])
    account = conn.execute("SELECT * FROM accounts WHERE id = ?", (post["account_id"],)).fetchone()
    allowed = permitted(conn, cfg, stream, datetime.fromtimestamp(cand["t_start"], UTC))
    if (post["platform"], clip["language"]) not in allowed:
        conn.execute("UPDATE posts SET status = 'cancelled', error = 'Erlaubnis weggefallen' WHERE id = ?", (post_id,))
        audit(conn, "publish", "publish.cancel", f"post:{post_id}", "cancelled", "Erlaubnis weggefallen")
        return "cancelled"
    if post["live"] != int(cfg.publish.live):
        conn.execute("UPDATE posts SET live = ? WHERE id = ?", (int(cfg.publish.live), post_id))
    levels = None
    if post["platform"] == "tiktok" and cfg.publish.live:
        try:
            levels = zc.tiktok_privacy_levels(account["zernio_account_id"])
        except Exception:
            levels = None  # Zernios TikTok-for-Business-Verbindung: Videos ohnehin nur PUBLIC_TO_EVERYONE
    body = build_body(cfg, post, account, _media_url(conn, zc, clip), levels, cover_ms(conn, clip["id"]))
    conn.execute("UPDATE posts SET status = 'sending' WHERE id = ?", (post_id,))
    try:
        code, resp = zc.create_post(body, post["idempotency_key"])
    except ZernioError as exc:
        if exc.status >= 500 or exc.status == 429 or exc.code == "idempotency_conflict":
            conn.execute("UPDATE posts SET status = 'scheduled' WHERE id = ?", (post_id,))
            raise  # Job-Schleife wiederholt; der Idempotenzschlüssel verhindert Doppelposts
        conn.execute("UPDATE posts SET status = 'failed', error = ? WHERE id = ?", (str(exc)[:500], post_id))
        audit(conn, "publish", "publish.failed", f"post:{post_id}", "failed", str(exc)[:300])
        await notify(f"❌ NICHT GEPOSTET: Post #{post_id} ({post['platform']}) – {exc}", [])
        return "failed"
    return await _apply(conn, cfg, post_id, resp.get("post", resp), notify, html)


async def _apply(conn: sqlite3.Connection, cfg: Config, post_id: int, zpost: dict, notify: Notify,
                 html: Notify | None = None) -> str:
    plat = (zpost.get("platforms") or [{}])[0]
    status = plat.get("status") or zpost.get("status")
    conn.execute("UPDATE posts SET zernio_post_id = ?, platform_post_id = ?, url = COALESCE(?, url) WHERE id = ?",
                 (zpost.get("_id"), plat.get("platformPostId"), plat.get("platformPostUrl"), post_id))
    if status == "failed":
        err = plat.get("errorMessage") or "unbekannt"
        conn.execute("UPDATE posts SET status = 'failed', error = ? WHERE id = ?", (err[:500], post_id))
        await notify(f"❌ NICHT GEPOSTET: Post #{post_id} – {err}", [])
        return "failed"
    if status == "published":
        conn.execute("UPDATE posts SET status = 'posted', posted_at = ? WHERE id = ?",
                     (plat.get("publishedAt") or iso(utcnow()), post_id))
        audit(conn, "publish", "publish.posted", f"post:{post_id}", "posted", plat.get("platformPostUrl") or "")
        if plat.get("platformPostUrl"):
            await after_published(conn, cfg, post_id, notify, html)
            return "posted"
    # noch in Arbeit oder Link fehlt (TikTok liefert ihn später)
    jobs.enqueue(conn, RESOLVE_JOB, {"post_id": post_id, "attempt": 1}, run_at=utcnow() + timedelta(minutes=2))
    return "pending"


async def resolve(conn: sqlite3.Connection, cfg: Config, zc: ZernioClient, post_id: int, attempt: int, notify: Notify,
                  html: Notify | None = None) -> None:
    post = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    if post is None or not post["zernio_post_id"] or (post["url"] and post["status"] == "posted"):
        return
    result = await _apply(conn, cfg, post_id, zc.get_post(post["zernio_post_id"]), notify, html) if attempt <= 15 else "gave_up"
    if result == "pending" and attempt >= 15:
        await notify(f"⚠️ Post #{post_id}: kein Link nach 30 Minuten – bitte in Zernio prüfen.", [])
    elif result == "pending":
        conn.execute("DELETE FROM jobs WHERE kind = ? AND status = 'pending' AND payload LIKE ?",
                     (RESOLVE_JOB, f'%"post_id": {post_id},%'))
        jobs.enqueue(conn, RESOLVE_JOB, {"post_id": post_id, "attempt": attempt + 1}, run_at=utcnow() + timedelta(minutes=2))


PLATFORM_NAMES = {"tiktok": "TikTok", "instagram": "Instagram", "youtube": "YouTube"}


def posted_banner(conn: sqlite3.Connection, post: sqlite3.Row) -> str:
    """Gut sichtbarer Kopf für Telegram (Andy, 18.11.): wo, auf welchem Konto, was, Link."""
    acc = conn.execute("SELECT handle, language FROM accounts WHERE id = ?", (post["account_id"],)).fetchone()
    clip = conn.execute(
        "SELECT c.id, c.hook_text, st.display_name FROM clips c JOIN candidates ca ON ca.id = c.candidate_id "
        "JOIN streams s ON s.id = ca.stream_id JOIN streamers st ON st.id = s.streamer_id WHERE c.id = ?",
        (post["clip_id"],)).fetchone()
    where = f"{PLATFORM_NAMES.get(post['platform'], post['platform'])} {acc['language'].upper()} (@{acc['handle']})" \
        if acc else post["platform"]
    what = f"Clip #{clip['id']} · {clip['display_name']} · „{clip['hook_text']}“" if clip else f"Post #{post['id']}"
    test = "" if post["live"] else " (Test: privat/Entwurf)"
    return f"✅ GEPOSTET{test} auf {where}\n{what}\n{post['url']}"


async def after_published(conn: sqlite3.Connection, cfg: Config, post_id: int, notify: Notify,
                          html: Notify | None = None) -> None:
    """Link ist da: Andy informieren; bei Kampagnen Einreichung mit Frist anlegen (manuell, V6)."""
    post = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    perm = conn.execute("SELECT p.* FROM permissions p JOIN clips c ON c.permission_id = p.id WHERE c.id = ?",
                        (post["clip_id"],)).fetchone()
    mode = "" if post["live"] else " (Test: privat/Entwurf)"
    if not perm or perm["kind"] != "campaign" or not post["is_paid"]:
        await notify(posted_banner(conn, post), [])
        return
    camp = conn.execute("SELECT * FROM campaigns WHERE id = ?", (perm["campaign_id"],)).fetchone()
    if not camp["submissions_open"]:
        await notify(f"{posted_banner(conn, post)}\n(Kampagne „{camp['title']}“: Einreichen gerade nicht möglich, "
                     "daher keine Einreichung.)", [])
        return
    deadline = camp["submit_deadline_minutes"] or 30
    posted = parse_iso(post["posted_at"]) if post["posted_at"] else utcnow()
    due = posted + timedelta(minutes=deadline)
    if conn.execute("SELECT 1 FROM submissions WHERE post_id = ?", (post_id,)).fetchone():
        return
    sid = conn.execute("INSERT INTO submissions (post_id, campaign_id, method, due_at, status) VALUES (?,?,'manual',?,'open')",
                       (post_id, camp["id"], iso(due))).lastrowid
    local = due.astimezone(ZoneInfo(cfg.timezone))
    if html is not None:
        # Andy (18.11.): Einreichen in Sekunden – Link antippen = kopieren, darunter direkt die Kampagnenseite
        await html(submit_card(conn, post, camp, f"bis {local:%H:%M} Uhr ({deadline} min nach dem Posten){mode}"),
                   [("Eingereicht", f"submitted:sub:{sid}")])
    else:
        await notify(
            f"{posted_banner(conn, post)}\n\n⏱ Jetzt einreichen{mode} – Kampagne: {camp['title']}\n{camp['url']}\n"
            f"Frist: bis {local:%H:%M} Uhr ({deadline} min nach dem Posten)",
            [("Eingereicht", f"submitted:sub:{sid}")],
        )
    jobs.enqueue(conn, REMIND_JOB, {"submission_id": sid},
                 run_at=due - timedelta(minutes=cfg.publish.submission_reminder_min))


def submit_card(conn: sqlite3.Connection, post: sqlite3.Row, camp: sqlite3.Row, deadline: str) -> str:
    """HTML für Telegram: Post-Link als Code (Antippen kopiert), Link zur Kampagnenseite zum Einfügen."""
    e = html_lib.escape
    banner = posted_banner(conn, post).split("\n")
    return (f"<b>{e(banner[0])}</b>\n{e(banner[1])}\n\n⏱ <b>Jetzt einreichen</b> {e(deadline)}\n"
            f"1️⃣ Link antippen = kopiert:\n<code>{e(post['url'] or '')}</code>\n"
            f"2️⃣ <a href=\"{e(camp['url'] or '')}\">{e(camp['title'])} öffnen</a> → Submit → einfügen")


async def remind(conn: sqlite3.Connection, submission_id: int, notify: Notify, html: Notify | None = None) -> None:
    s = conn.execute("SELECT s.*, p.url FROM submissions s JOIN posts p ON p.id = s.post_id WHERE s.id = ?",
                     (submission_id,)).fetchone()
    if s and s["status"] == "open" and html is not None:
        camp = conn.execute("SELECT title, url FROM campaigns WHERE id = ?", (s["campaign_id"],)).fetchone()
        await html(f"⏰ <b>Erinnerung:</b> Einreichung #{submission_id} läuft bald ab.\n<code>{html_lib.escape(s['url'] or '')}</code>\n"
                   f"<a href=\"{html_lib.escape(camp['url'] or '')}\">{html_lib.escape(camp['title'])} öffnen</a>",
                   [("Eingereicht", f"submitted:sub:{submission_id}")])
    elif s and s["status"] == "open":
        await notify(f"Erinnerung: Einreichung #{submission_id} läuft bald ab. Link: {s['url']}",
                     [("Eingereicht", f"submitted:sub:{submission_id}")])


def language_from(handle: str, profile_name: str) -> str:
    """Sprache aus Handle (…de / …en, z. B. leonida.clip.de) oder Profilnamen („DE“); sonst en."""
    for text in (handle or "", profile_name or ""):
        t = text.lower().strip("@ ")
        if re.search(r"(^|[._\- ])de$", t):
            return "de"
        if re.search(r"(^|[._\- ])en$", t):
            return "en"
    return "en"


def sync_accounts(conn: sqlite3.Connection, zc: ZernioClient) -> int:
    """Konten aus Zernio übernehmen (GET /v1/accounts: _id, platform, username, profileId, isActive).

    Sprache aus Handle bzw. Profilnamen, per CLI änderbar. Profile/Health sind nur Zusatzinfos und dürfen fehlen.
    """
    try:
        profiles = {p.get("_id"): p.get("name", "") for p in zc.profiles()}
    except Exception:
        profiles = {}
    n = 0
    for a in zc.accounts():
        aid = a.get("_id") or a.get("accountId") or a.get("id")
        if not aid:
            continue
        prof = a.get("profileId")
        if isinstance(prof, dict):  # die API liefert das Profil teils als Objekt
            pname = prof.get("name", "") or profiles.get(prof.get("_id"), "")
        else:
            pname = profiles.get(prof, "")
        handle = (a.get("username") or a.get("displayName") or aid).lstrip("@")
        lang = language_from(handle, pname)
        status = "active" if a.get("isActive", True) else "inactive"
        exists = conn.execute("SELECT id FROM accounts WHERE zernio_account_id = ?", (aid,)).fetchone()
        if exists:
            conn.execute("UPDATE accounts SET handle = ?, profile_name = ?, platform = ?, status = ? WHERE id = ?",
                         (handle, pname, a.get("platform"), status, exists["id"]))
        else:
            conn.execute(
                "INSERT INTO accounts (platform, handle, language, brand, zernio_account_id, min_gap_minutes, status, "
                "warmup_started_at, profile_name) VALUES (?,?,?,?,?,NULL,?,?,?)",
                (a.get("platform"), handle, lang, "Leonida Clips" + (" DE" if lang == "de" else ""), aid, status,
                 iso(utcnow()), pname),
            )
        n += 1
    return n
