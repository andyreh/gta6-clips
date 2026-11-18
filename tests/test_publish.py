"""M9: Freigegebener Clip → geplanter Post → Senden → Link gespeichert → Einreichungs-Job mit Frist."""

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from clips.core import flags, jobs
from clips.core.db import iso
from clips.core.telegram import handle_callback, handle_command
from clips.publish import captions_text, pacing, publisher
from clips.publish.zernio import ZernioClient
from clips.rights import registry
from clips.rights.rules import Rules

from test_gate import _clip

NOW = datetime(2026, 11, 19, 16, 0, tzinfo=UTC)  # 17 Uhr Berlin, keine Ruhezeit


class Inbox:
    def __init__(self):
        self.messages = []

    async def __call__(self, text, buttons):
        self.messages.append((text, buttons))


def fake_zernio(record, status="published", url="https://www.tiktok.com/@x/video/1"):
    def handler(req: httpx.Request):
        record.append((req.method, req.url.path, req.headers.get("Idempotency-Key"),
                       json.loads(req.content) if req.content and req.method == "POST" and "posts" in req.url.path else None))
        if req.url.path.endswith("/media/presign"):
            return httpx.Response(200, json={"uploadUrl": "https://up.example/x", "publicUrl": "https://media.zernio.com/temp/x.mp4",
                                             "key": "k", "expiresIn": 3600})
        if req.url.host == "up.example":
            return httpx.Response(200)
        if req.url.path.endswith("/posts") and req.method == "POST":
            return httpx.Response(201, json={"post": {"_id": "zp1", "status": status, "platforms": [
                {"platform": "tiktok", "status": status, "platformPostId": "p1", "platformPostUrl": url}]}})
        if "/posts/zp1" in req.url.path:
            return httpx.Response(200, json={"post": {"_id": "zp1", "status": "published", "platforms": [
                {"platform": "tiktok", "status": "published", "platformPostUrl": "https://www.tiktok.com/@x/video/9"}]}})
        return httpx.Response(404, json={"error": "nf"})

    return ZernioClient("sk_test", httpx.Client(transport=httpx.MockTransport(handler)))


def _account(conn, platform="tiktok", lang="de", started=NOW - timedelta(days=10)):
    return conn.execute(
        "INSERT INTO accounts (platform, handle, language, zernio_account_id, status, warmup_started_at) VALUES (?,?,?,?, 'active', ?)",
        (platform, f"{platform}-{lang}", lang, f"z-{platform}-{lang}", iso(started))).lastrowid


def _approved_clip(conn, cfg, ff, tmp_path, **over):
    _, clip_id = _clip(conn, cfg, ff, tmp_path, **over)
    conn.execute("UPDATE clips SET approved_by = 'andy', gate_passed = 1 WHERE id = ?", (clip_id,))
    return clip_id


@pytest.fixture
def ff(cfg):
    from clips.core import tools
    try:
        return tools.ffmpeg(cfg)
    except tools.ToolError:
        pytest.skip("ffmpeg fehlt")


# ---------------------------------------------------------------- Texte und Takt


def test_texts_paid_and_required():
    rules = Rules(disclosure_required=True, required_hashtags=["KaiCenat"], required_description="Link: kick.com/x")
    chief = {"hashtags": ["#gta6", "#gtavi", "#kaicenat", "#fail"], "beschreibung_en": "Kai launches into orbit.",
             "titel_en": "Kai launches"}
    tags = captions_text.hashtags(chief, rules)
    assert tags[0] == "#KaiCenat" and len(tags) == 4  # Duplikat (#kaicenat) entfernt
    desc = captions_text.description(chief, rules, "en", "@kaicenat", "Twitch")
    # Hinweis am Ende der ersten Zeile bzw. des Titels, nicht als erstes Wort (Andy, 18.11.)
    assert desc.startswith("Kai launches into orbit. #ad\n") and "Clip: @kaicenat (Twitch)" in desc and "Link: kick.com/x" in desc
    assert captions_text.title(chief, "en", rules) == "Kai launches #ad"
    long = dict(chief, titel_en="Kai launches himself into orbit with the craziest car ramp anyone has ever seen")
    t = captions_text.title(long, "en", rules, limit=100)
    assert t.endswith(" #ad") and len(t) <= captions_text.VISIBLE_TITLE
    # Plattform zeigt den Hinweis selbst (TikTok live, Instagram mit Facebook Login): Text bleibt sauber
    assert captions_text.description(chief, rules, "en", "@kaicenat", "Twitch", platform_label=True).startswith("Kai")
    assert captions_text.title(chief, "en", rules, platform_label=True) == "Kai launches"
    # schreibt die Redaktion die Kennzeichnung selbst, wird sie entfernt (sonst doppelt bzw. trotz Schalter im Text)
    chief_ad = dict(chief, beschreibung_en="Ad | Kai launches into orbit.", titel_en="Ad | Kai launches")
    assert captions_text.description(chief_ad, rules, "en", "@k", "Twitch", platform_label=True).startswith("Kai")
    assert captions_text.title(chief_ad, "en", rules) == "Kai launches #ad"


def test_platform_label_where_the_platform_shows_it(conn, cfg):
    live = cfg.model_copy(update={"publish": cfg.publish.model_copy(update={"live": True})})
    tt = conn.execute("SELECT * FROM accounts WHERE id = ?", (_account(conn, "tiktok"),)).fetchone()
    ig = conn.execute("SELECT * FROM accounts WHERE id = ?", (_account(conn, "instagram"),)).fetchone()
    yt = conn.execute("SELECT * FROM accounts WHERE id = ?", (_account(conn, "youtube"),)).fetchone()
    assert publisher.platform_label(live, "tiktok", tt) and not publisher.platform_label(cfg, "tiktok", tt)
    assert not publisher.platform_label(live, "instagram", ig) and not publisher.platform_label(live, "youtube", yt)
    pid = conn.execute("INSERT INTO posts (account_id, platform, title, description, hashtags, is_paid, status, idempotency_key) "
                       "VALUES (?, 'tiktok', 't', 'x', '[]', 1, 'scheduled', 'k9')", (tt["id"],)).lastrowid
    post = conn.execute("SELECT * FROM posts WHERE id = ?", (pid,)).fetchone()
    settings = publisher.build_body(live, post, tt, "u", cover=3000)["platforms"][0]["platformSpecificData"]["tiktokSettings"]
    assert settings["commercialContentType"] == "brand_content" and settings["video_cover_timestamp_ms"] == 3000


def test_pacing_warmup_gap_and_quiet(conn, cfg):
    aid = _account(conn, started=NOW)
    acc = conn.execute("SELECT * FROM accounts WHERE id = ?", (aid,)).fetchone()
    # Start mit maximalem Output (Andy, 18.11.): TikTok 15 (Schnittstellen-Grenze), sonst 30, kein Anlauf
    assert pacing.daily_cap(cfg, acc, NOW) == 15 and pacing.daily_cap(cfg, acc, NOW + timedelta(days=7)) == 15
    ig = conn.execute("SELECT * FROM accounts WHERE id = ?", (_account(conn, "instagram", started=NOW),)).fetchone()
    assert pacing.daily_cap(cfg, ig, NOW) == 30
    ramp = cfg.pacing.model_copy(update={"start_per_day": 5, "max_per_day": {"tiktok": 12, "instagram": 4}})
    rcfg = cfg.model_copy(update={"pacing": ramp})
    assert pacing.daily_cap(rcfg, acc, NOW) == 5 and pacing.daily_cap(rcfg, acc, NOW + timedelta(days=7)) == 12
    assert pacing.daily_cap(rcfg, ig, NOW) == 4
    t1 = pacing.next_slot(conn, cfg, acc, NOW)
    conn.execute("INSERT INTO posts (account_id, status, scheduled_at) VALUES (?, 'scheduled', ?)", (aid, iso(t1)))
    t2 = pacing.next_slot(conn, cfg, acc, NOW)
    assert t2 - t1 >= timedelta(minutes=cfg.pacing.min_gap_minutes)
    night = datetime(2026, 11, 19, 1, 30, tzinfo=UTC)  # 2:30 Berlin → DE-Ruhezeit bis 7 Uhr
    acc2 = conn.execute("SELECT * FROM accounts WHERE id = ?", (_account(conn, "youtube"),)).fetchone()
    assert not pacing._in_quiet(cfg, "de", pacing.next_slot(conn, cfg, acc2, night))


# ---------------------------------------------------------------- Ende-zu-Ende


async def test_plan_send_and_link(conn, cfg, ff, tmp_path):
    clip_id = _approved_clip(conn, cfg, ff, tmp_path)
    _account(conn, "tiktok")
    _account(conn, "youtube")
    ids = publisher.plan(conn, cfg, clip_id, NOW)
    assert len(ids) == 2 and conn.execute("SELECT COUNT(*) FROM jobs WHERE kind = ?", (publisher.SEND_JOB,)).fetchone()[0] == 2
    assert publisher.plan(conn, cfg, clip_id, NOW) == []  # idempotent
    rec, inbox = [], Inbox()
    zc = fake_zernio(rec)
    tt = next(i for i in ids if conn.execute("SELECT platform FROM posts WHERE id = ?", (i,)).fetchone()[0] == "tiktok")
    assert await publisher.send(conn, cfg, zc, tt, inbox) == "posted"
    body = next(r[3] for r in rec if r[3])
    settings = body["platforms"][0]["platformSpecificData"]["tiktokSettings"]
    assert settings["draft"] is True and "privacy_level" not in settings  # Testbetrieb: nur Entwurf
    assert body["publishNow"] is True and next(r[2] for r in rec if r[3])  # Idempotency-Key gesetzt
    post = conn.execute("SELECT * FROM posts WHERE id = ?", (tt,)).fetchone()
    assert post["status"] == "posted" and post["url"].startswith("https://www.tiktok.com")
    assert inbox.messages[-1][0].startswith("✅ GEPOSTET (Test: privat/Entwurf) auf ") and "Clip #" in inbox.messages[-1][0]


async def test_stop_holds_and_revoke_cancels(conn, cfg, ff, tmp_path):
    clip_id = _approved_clip(conn, cfg, ff, tmp_path)
    _account(conn, "tiktok")
    [pid] = [i for i in publisher.plan(conn, cfg, clip_id, NOW)]
    handle_command(conn, cfg, "stop")
    rec = []
    assert await publisher.send(conn, cfg, fake_zernio(rec), pid, Inbox()) == "held" and rec == []
    handle_callback(conn, "release_stop")
    for p in registry.list_permissions(conn):
        registry.revoke(conn, p["id"], "Test")
    assert await publisher.send(conn, cfg, fake_zernio(rec), pid, Inbox()) == "cancelled" and rec == []


async def test_instagram_skipped_in_test_mode_and_youtube_private(conn, cfg, ff, tmp_path):
    clip_id = _approved_clip(conn, cfg, ff, tmp_path, zielplattformen=["youtube", "instagram"])
    _account(conn, "instagram")
    _account(conn, "youtube")
    [pid] = publisher.plan(conn, cfg, clip_id, NOW)
    post = conn.execute("SELECT * FROM posts WHERE id = ?", (pid,)).fetchone()
    acc = conn.execute("SELECT * FROM accounts WHERE id = ?", (post["account_id"],)).fetchone()
    body = publisher.build_body(cfg, post, acc, "https://m/x.mp4")
    assert post["platform"] == "youtube" and body["platforms"][0]["platformSpecificData"]["visibility"] == "private"
    live = cfg.model_copy(update={"publish": cfg.publish.model_copy(update={"live": True})})
    assert publisher.build_body(live, post, acc, "u")["platforms"][0]["platformSpecificData"]["visibility"] == "public"


async def test_campaign_submission_with_deadline(conn, cfg, ff, tmp_path):
    clip_id = _approved_clip(conn, cfg, ff, tmp_path)
    # Erlaubnis des Clips auf eine Kampagne umstellen
    cid = conn.execute("INSERT INTO campaigns (source, external_id, title, url, status, submit_deadline_minutes) "
                       "VALUES ('content_rewards','c1','Bob GTA','https://contentrewards.com/c/campaigns/c1','active',30)").lastrowid
    perm_id = conn.execute("SELECT permission_id FROM clips WHERE id = ?", (clip_id,)).fetchone()[0]
    conn.execute("UPDATE permissions SET kind = 'campaign', campaign_id = ?, disclosure_required = 1 WHERE id = ?", (cid, perm_id))
    _account(conn, "tiktok")
    [pid] = [p for p in publisher.plan(conn, cfg, clip_id, NOW)
             if conn.execute("SELECT platform FROM posts WHERE id = ?", (p,)).fetchone()[0] == "tiktok"]
    inbox = Inbox()
    assert await publisher.send(conn, cfg, fake_zernio([], url=None), pid, inbox) == "pending"  # TikTok-Link kommt später
    await publisher.resolve(conn, cfg, fake_zernio([]), pid, 1, inbox)
    sub = conn.execute("SELECT * FROM submissions WHERE post_id = ?", (pid,)).fetchone()
    assert sub and sub["status"] == "open" and sub["method"] == "manual"
    text, buttons = inbox.messages[-1]
    assert text.startswith("✅ GEPOSTET") and "@tiktok-de" in text  # sichtbarer Hinweis: wo, welches Konto
    assert "Jetzt einreichen" in text and "contentrewards.com" in text and buttons == [("Eingereicht", f"submitted:sub:{sub['id']}")]
    assert conn.execute("SELECT 1 FROM jobs WHERE kind = ?", (publisher.REMIND_JOB,)).fetchone()
    assert "erledigt" in handle_callback(conn, f"submitted:sub:{sub['id']}")
    post = conn.execute("SELECT * FROM posts WHERE id = ?", (pid,)).fetchone()
    assert post["is_paid"] == 1 and "#Werbung" in post["description"].split("\n")[0]
    # HTML-Karte: Link als Code (Antippen kopiert) und direkter Link zur Kampagnenseite
    camp = conn.execute("SELECT * FROM campaigns WHERE id = ?", (cid,)).fetchone()
    card = publisher.submit_card(conn, post, camp, "bis 17:30 Uhr")
    assert f"<code>{post['url']}</code>" in card and 'href="https://contentrewards.com/c/campaigns/c1"' in card
    # Einreichen geschlossen (Tomo, 18.11.): weiter posten, aber keine Einreichung
    conn.execute("UPDATE campaigns SET submissions_open = 0 WHERE id = ?", (cid,))
    conn.execute("DELETE FROM submissions WHERE post_id = ?", (pid,))
    await publisher.after_published(conn, cfg, pid, inbox)
    assert "Einreichen gerade nicht möglich" in inbox.messages[-1][0] and inbox.messages[-1][1] == []
    assert conn.execute("SELECT 1 FROM submissions WHERE post_id = ?", (pid,)).fetchone() is None


def test_sync_accounts_language_from_handle_and_profile(conn):
    def handler(req):
        if req.url.path.endswith("/profiles"):
            return httpx.Response(200, json={"profiles": [{"_id": "p1", "name": "Default"}, {"_id": "p2", "name": "DE"}]})
        return httpx.Response(200, json={"accounts": [
            {"_id": "a1", "platform": "tiktok", "username": "leonida.clips.en", "profileId": {"_id": "p1", "name": "Default"}, "isActive": True},
            {"_id": "a2", "platform": "tiktok", "username": "leonida.clip.de", "profileId": "p1", "isActive": True},
            {"_id": "a3", "platform": "instagram", "username": "leonidaclips", "profileId": "p2", "isActive": False}]})

    zc = ZernioClient("sk", httpx.Client(transport=httpx.MockTransport(handler)))
    assert publisher.sync_accounts(conn, zc) == 3
    rows = {r["handle"]: (r["language"], r["status"]) for r in conn.execute("SELECT handle, language, status FROM accounts")}
    assert rows == {"leonida.clips.en": ("en", "active"), "leonida.clip.de": ("de", "active"), "leonidaclips": ("de", "inactive")}


def test_instagram_paid_label_only_with_facebook_login(conn, cfg):
    aid = _account(conn, "instagram", "en")
    acc = conn.execute("SELECT * FROM accounts WHERE id = ?", (aid,)).fetchone()
    pid = conn.execute("INSERT INTO posts (account_id, platform, title, description, hashtags, is_paid, status, idempotency_key) "
                       "VALUES (?, 'instagram', 't', 'Ad | x', '[]', 1, 'scheduled', 'k1')", (aid,)).lastrowid
    post = conn.execute("SELECT * FROM posts WHERE id = ?", (pid,)).fetchone()
    assert "isPaidPartnership" not in publisher.build_body(cfg, post, acc, "u")["platforms"][0]["platformSpecificData"]
    conn.execute("UPDATE accounts SET paid_label_ok = 1 WHERE id = ?", (aid,))
    acc = conn.execute("SELECT * FROM accounts WHERE id = ?", (aid,)).fetchone()
    assert publisher.build_body(cfg, post, acc, "u")["platforms"][0]["platformSpecificData"]["isPaidPartnership"] is True


async def test_carousel_posts_only_to_same_language(conn, cfg, tmp_path):
    from clips.carousel import publish as cpub

    live = cfg.model_copy(update={"publish": cfg.publish.model_copy(update={"live": True})})
    folder = tmp_path / "launch-en"
    folder.mkdir()
    for i in range(1, 4):
        (folder / f"slide-{i}.jpg").write_bytes(b"\xff\xd8jpg")
    for lang in ("de", "en"):
        conn.execute("INSERT INTO carousels (slug, lang, dir, caption, status, created_at) VALUES "
                     "('launch', ?, ?, '1 day left 🌴\n\n#gta6 #gtavi', 'approved', '2026-11-18T00:00:00Z')", (lang, str(folder)))
    _account(conn, "tiktok", "en")
    _account(conn, "instagram", "en")
    rec, inbox = [], Inbox()
    zc = fake_zernio(rec)
    assert await cpub.publish(conn, live, zc, 1, inbox) == []  # DE: kein DE-Konto
    assert conn.execute("SELECT status FROM carousels WHERE id = 1").fetchone()[0] == "skipped"
    out = await cpub.publish(conn, live, zc, 2, inbox)
    assert len(out) == 2 and conn.execute("SELECT status FROM carousels WHERE id = 2").fetchone()[0] == "posted"
    posts = [b for (m, path, _k, b) in rec if b]
    assert sorted(b["platforms"][0]["accountId"] for b in posts) == ["z-instagram-en", "z-tiktok-en"]
    assert all(len(b["mediaItems"]) == 3 and b["mediaItems"][0]["type"] == "image" for b in posts)
    tt = next(b for b in posts if b["platforms"][0]["platform"] == "tiktok")["platforms"][0]["platformSpecificData"]
    assert tt["tiktokSettings"]["title"] == "1 day left 🌴" and tt["tiktokSettings"]["privacy_level"] == "PUBLIC_TO_EVERYONE"
    assert tt["tiktokSettings"]["auto_add_music"] is True and "automatisch gewählt" in inbox.messages[-1][0]
    assert "✅ GEPOSTET auf TikTok EN" in inbox.messages[-1][0]
    assert await cpub.publish(conn, live, zc, 2, inbox) == []  # nicht doppelt


def test_carousel_waits_for_quiet_hours(cfg):
    from clips.carousel import publish as cpub

    night_us = datetime(2026, 11, 18, 8, 0, tzinfo=UTC)  # 9 Uhr Berlin: EN-Ruhezeit bis 13 Uhr
    assert cpub.first_slot(cfg, "en", night_us).astimezone(pacing.ZoneInfo(cfg.timezone)).hour == 13
    assert cpub.first_slot(cfg, "de", night_us) == night_us


def test_carousel_music_from_commercial_library():
    from clips.carousel import publish as cpub

    tracks = [{"rank": 1, "id": "a", "name": "Jazz", "genres": ["JAZZ"], "clip": {"id": "ca"}},
              {"rank": 2, "id": "b", "name": "Sound", "genres": ["ALL"], "clip": {"id": "cb"}},
              {"rank": 3, "id": "c", "name": "Time Back", "genres": ["ELECTRONIC", "HIP_HOP/RAP"], "clip": {"id": "cc"}},
              {"rank": 4, "id": "d", "name": "Rap ohne Clip", "genres": ["HIP_HOP/RAP"]}]
    best = cpub.pick_track(tracks)
    assert best["name"] == "Time Back" and cpub.music_id(best) == "cc"
    assert cpub.pick_track([]) is None and cpub.pick_track([tracks[1]]) is None
    row = {"id": 1, "caption": "1 day left 🌴\n#gta6", "lang": "en"}
    acc = {"platform": "tiktok", "zernio_account_id": "z"}
    tt = cpub.body(row, acc, ["u"], None, best)["platforms"][0]["platformSpecificData"]["tiktokSettings"]
    assert tt["musicSoundInfo"] == {"musicSoundId": "cc"} and tt["auto_add_music"] is False
