"""Themenradar: Twitch-Daten → drei Post-Ideen → Andy wählt per Knopf → Karussell zur Freigabe."""

from datetime import UTC, datetime

from clips.carousel import render
from clips.core.db import iso
from clips.core.telegram import handle_callback
from clips.discovery import LiveStream
from clips.editor.llm import LLM
from clips.radar import run as radar

from test_editor import FakeClient

NOW = datetime(2026, 11, 20, 14, 0, tzinfo=UTC)  # nach dem Release: nur GTA VI


def _clip(name, title, views, lang="en"):
    return {"broadcaster_name": name, "title": title, "view_count": views, "language": lang,
            "url": f"https://clips.twitch.tv/{name}"}


def _stream(name, viewers, lang="en"):
    return LiveStream(platform="twitch", stream_id=name, user_id=name, login=name.lower(), display_name=name,
                      title="GTA 6", viewer_count=viewers, language=lang, started_at=NOW, game="Grand Theft Auto VI")


class FakeTwitch:
    def __init__(self):
        self.games = []

    def game_id(self, name):
        self.games.append(name)
        return "g6" if name == "Grand Theft Auto VI" else "g5"

    def clips(self, game_id, started_at, first=100):
        assert started_at.tzinfo is not None
        return [_clip("xQc", "police chase into the ocean", 210_000), _clip("Kai", "STORY ENDING reaction", 500_000),
                _clip("Papaplatte", "Physik-Chaos am Strand", 90_000, "de"), _clip("Tiny", "small", 50),
                _clip("Juan", "carro volando", 80_000, "es"), _clip("xQc", "police chase into the ocean", 200_000),
                *[_clip(f"S{n}", f"moment {n}", 10_000 - n) for n in range(6)]]

    def streams(self, **kw):
        return [_stream("xQc", 85_000), _stream("Papaplatte", 40_000, "de"), _stream("Kai", 30_000)]


SLIDES = {"kicker": "GERADE", "gross": "155K", "unterzeile": "schauen GTA 6 auf Twitch", "intro_titel": "DER HYPE IST ECHT",
          "intro_text": "So viele Menschen schauen gerade GTA 6 auf Twitch.", "liste1_titel": "TOP STREAMS",
          "liste1": ["xQc – 85.000", "Papaplatte – 40.000", "Kai – 30.000", ""],
          "liste2_titel": "DEUTSCH", "liste2": ["Papaplatte – 40.000", "ein sehr sehr langer Eintrag, der nicht mehr aufs Bild passt"],
          "caption": "Wen schaut ihr heute Abend?", "hashtags": ["#gta6", "gtavi", "#zu viel"]}
IDEA = {"titel": "Live-Zuschauer", "warum": "155.000 Zuschauer gerade live", "de": SLIDES, "en": SLIDES}


def test_collect_filters_spoilers_languages_and_duplicates(cfg):
    tw = FakeTwitch()
    items = radar.collect(cfg, tw, NOW)
    titles = [i.title for i in items]
    assert tw.games == ["Grand Theft Auto VI"]  # nach dem Release kein GTA V mehr
    assert titles[0] == "police chase into the ocean" and items[0].views == 210_000
    assert "STORY ENDING reaction" not in titles and "carro volando" not in titles and "small" not in titles
    assert titles.count("police chase into the ocean") == 1
    early = FakeTwitch()
    radar.collect(cfg, early, datetime(2026, 11, 18, 12, 0, tzinfo=UTC))
    assert early.games == ["Grand Theft Auto VI"]  # seit 18.11. nur GTA 6 (keine Zusatzspiele mehr)


def test_live_stats(cfg):
    [g] = radar.live_stats(cfg, FakeTwitch(), NOW)
    assert g["zuschauer_gesamt"] == 155_000 and g["kanaele"] == 3 and g["groesste"][0]["streamer"] == "xQc"
    assert g["groesste_deutsch"] == [{"streamer": "Papaplatte", "zuschauer": 40_000}]


def test_texts_fit_the_slides():
    t = radar.texts_for("en", radar.Slides(**SLIDES), NOW)
    assert t.tag == "GTA VI · RADAR Nov 20" and t.countdown_big == "155K" and t.icons == ("▶", "★")
    assert t.expect[3] == "" and len(t.fair) == 4 and t.fair[1].endswith("…")
    assert all(len(x) <= radar.LIMITS["item"] for x in t.fair)
    assert t.caption.endswith("#gta6 #gtavi") and "not affiliated with Rockstar Games" in t.caption
    page = render.page_html(t, "<svg/>", "AAAA")
    assert "85.000" in page and "★" in page and "1 DAY" not in page


async def test_ideas_then_build_on_button(conn, cfg, monkeypatch):
    conn.execute("INSERT INTO accounts (platform, handle, language, zernio_account_id, status, warmup_started_at) "
                 "VALUES ('tiktok', 'leonida.clips.en', 'en', 'z1', 'active', ?)", (iso(NOW),))
    conn.execute("INSERT INTO outreach_candidates (platform, login, contacted_at) VALUES ('twitch', 'papaplatte', ?)",
                 (iso(NOW),))
    (cfg.data_path / "outreach").mkdir(parents=True, exist_ok=True)
    (cfg.data_path / "outreach" / "kontakte-2026-11-17.csv").write_text("kanal;geschaeftsmail\nS0;s0@x.de\n",
                                                                        encoding="utf-8")
    msgs = []

    async def notify(text, buttons):
        msgs.append((text, buttons))

    llm = LLM(conn, cfg, FakeClient([{"vorschlaege": [IDEA, dict(IDEA, titel="Zwei"), dict(IDEA, titel="Drei")]}]))
    ids = await radar.run(conn, cfg, FakeTwitch(), llm, notify, NOW)
    assert len(ids) == 3 and len(msgs) == 4
    head = msgs[0][0]
    assert "155k Zuschauer" in head and "xQc (210k)" in head and "Papaplatte" not in head and "S0" not in head
    assert msgs[1][0].startswith("Idee 1: Live-Zuschauer") and msgs[1][1] == [("Bauen", f"build:radar:{ids[0]}")]
    assert await radar.run(conn, cfg, FakeTwitch(), llm, notify, NOW) == []  # einmal pro Tag

    assert "wird gebaut" in handle_callback(conn, f"build:radar:{ids[0]}")
    assert "schon" in handle_callback(conn, f"build:radar:{ids[0]}")
    assert conn.execute("SELECT 1 FROM jobs WHERE kind = ?", (radar.BUILD_JOB,)).fetchone()
    created = []

    def fake_create(conn_, cfg_, slug, lang, texts=None, seed=19):
        created.append((slug, lang, texts.countdown_big))
        return conn_.execute("INSERT INTO carousels (slug, lang, dir, caption, created_at) VALUES (?,?,?,?,?)",
                             (slug, lang, "/tmp/x", texts.caption, iso(NOW))).lastrowid

    monkeypatch.setattr(radar.review, "create", fake_create)
    sent = []

    async def send_carousel(cid):
        sent.append(cid)

    out = await radar.build(conn, cfg, ids[0], send_carousel, notify, NOW)
    assert out == sent and created == [(f"radar-{ids[0]}", "en", "155K")]  # nur EN-Konto verbunden
    assert conn.execute("SELECT status FROM radar_ideas WHERE id = ?", (ids[0],)).fetchone()[0] == "built"
