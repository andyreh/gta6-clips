"""Themenradar: meistgesehene GTA-Clips → Themen + Trend-Karussell (nur Text auf eigener Grafik)."""

from datetime import UTC, datetime

from clips.carousel import render
from clips.core.db import iso
from clips.editor.llm import LLM
from clips.radar import run as radar

from test_editor import FakeClient

NOW = datetime(2026, 11, 20, 14, 0, tzinfo=UTC)  # nach dem Release: nur GTA VI


def _clip(name, title, views, lang="en"):
    return {"broadcaster_name": name, "title": title, "view_count": views, "language": lang,
            "url": f"https://clips.twitch.tv/{name}"}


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


SLIDES = {"kicker": "TOP 8", "gross": "TRENDS", "unterzeile": "auf Twitch", "intro_titel": "WAS HEUTE LIEF",
          "intro_text": "Die meistgesehenen GTA-Clips der letzten 24 Stunden.", "liste1_titel": "PLATZ 1–4",
          "liste1": ["xQc: Verfolgungsjagd ins Meer", "Papaplatte: Physik-Chaos am Strand", "S0: moment 0", "S1: moment 1"],
          "liste2_titel": "PLATZ 5–8", "liste2": ["S2: moment 2", "S3: moment 3", "S4: moment 4",
                                                 "S5: ein sehr sehr langer Eintrag, der nicht mehr aufs Bild passt"],
          "caption": "Welcher Moment war euer Favorit?", "hashtags": ["#gta6", "gtavi", "#zu viel"]}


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
    assert "Grand Theft Auto V" in early.games


def test_texts_fit_the_slides():
    t = radar.texts_for("en", radar.Slides(**SLIDES), NOW)
    assert t.tag == "GTA VI · TRENDS Nov 20" and t.countdown_big == "TRENDS" and t.icons == ("▶", "★") and len(t.expect) == 4 and len(t.fair) == 4
    assert all(len(x) <= radar.LIMITS["item"] for x in t.fair) and t.fair[3].endswith("…")
    assert t.caption.endswith("#gta6 #gtavi") and "not affiliated with Rockstar Games" in t.caption
    page = render.page_html(t, "<svg/>", "AAAA")
    assert "Verfolgungsjagd" in page and "★" in page and "1 DAY" not in page


async def test_run_sends_topics_and_carousel_per_account_language(conn, cfg, monkeypatch):
    conn.execute("INSERT INTO accounts (platform, handle, language, zernio_account_id, status, warmup_started_at) "
                 "VALUES ('tiktok', 'leonida.clips.en', 'en', 'z1', 'active', ?)", (iso(NOW),))
    conn.execute("INSERT INTO outreach_candidates (platform, login, contacted_at) VALUES ('twitch', 'papaplatte', ?)",
                 (iso(NOW),))
    (cfg.data_path / "outreach").mkdir(parents=True, exist_ok=True)
    (cfg.data_path / "outreach" / "kontakte-2026-11-17.csv").write_text("kanal;geschaeftsmail\nS0;s0@x.de\n",
                                                                        encoding="utf-8")
    created = []

    def fake_create(conn_, cfg_, slug, lang, texts=None, seed=19):
        created.append((slug, lang, texts.countdown_big))
        return conn_.execute("INSERT INTO carousels (slug, lang, dir, caption, created_at) VALUES (?,?,?,?,?)",
                             (slug, lang, "/tmp/x", texts.caption, iso(NOW))).lastrowid

    monkeypatch.setattr(radar.review, "create", fake_create)
    msgs, sent = [], []

    async def notify(text, buttons):
        msgs.append(text)

    async def send_carousel(cid):
        sent.append(cid)

    reply = {"themen": [{"titel": "Polizei-Chaos", "warum": "3 der Top-5-Clips, 230k Aufrufe"}],
             "karussell": {"de": SLIDES, "en": SLIDES}}
    llm = LLM(conn, cfg, FakeClient([reply]))
    ids = await radar.run(conn, cfg, FakeTwitch(), llm, notify, send_carousel, NOW)
    assert ids == sent and created == [("radar-20261120", "en", "TRENDS")]  # nur EN-Konto verbunden
    assert "Polizei-Chaos" in msgs[0] and "xQc (210k)" in msgs[0] and "Papaplatte" not in msgs[0]
    assert "S0" not in msgs[0] and "S1" in msgs[0]  # S0 steht in der Kontaktliste
    assert await radar.run(conn, cfg, FakeTwitch(), llm, notify, send_carousel, NOW) == []  # einmal pro Tag
