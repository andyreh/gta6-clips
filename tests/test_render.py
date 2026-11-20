"""M7: Ein Testkandidat wird in < 60 s zu einer Datei, die die ffprobe-Prüfungen besteht."""

import json
import time

import httpx
import pytest

from clips.core import tools
from clips.editor import pipeline
from clips.editor.llm import LLM
from clips.render import captions, layout
from clips.render import jobs as render_jobs
from clips.render import ffmpeg as rf

from test_editor import VIS_OK, FakeClient, _candidate, decision


@pytest.fixture
def ff(cfg):
    try:
        return tools.ffmpeg(cfg)
    except tools.ToolError:
        pytest.skip("ffmpeg fehlt")


def test_chunks_and_ass_structure():
    words = [{"w": w, "s": i * 0.4, "e": i * 0.4 + 0.35} for i, w in enumerate("eins zwei drei. vier fünf".split())]
    groups = captions.chunks(words)
    assert [len(g) for g in groups] == [3, 2]  # Satzende beendet die Zeile
    ass = captions.build_ass(duration=10, hook="HOOK {x}", credit="@bob", words=words, ad_label="Werbung", style="b")
    assert "Werbung" in ass and "HOOK (x)" in ass and "EINS" in ass  # Stil b: Großbuchstaben
    assert ass.count("\nStyle: ") == 5 and "PlayResY: 1920" in ass


NO_BOX = layout.Box(found=False, x=0, y=0, w=0, h=0)


def test_layout_choice_keeps_everything_visible():
    none = layout.Regions(facecam=NO_BOX, chat=NO_BOX)
    assert layout.choose_layout("split_facecam", none) == "gameplay_blurpad"
    assert layout.choose_layout("gameplay_crop", None) == "gameplay_blurpad"  # kein blinder Mittelausschnitt
    full = layout.Regions(facecam=layout.Box(found=True, x=0, y=0, w=0.9, h=0.9), chat=NO_BOX)
    assert layout.choose_layout("split_facecam", full) == "gameplay_crop"  # nur Kamera: Ausschnitt aufs Gesicht
    cam = layout.Regions(facecam=layout.Box(found=True, x=0.02, y=0.55, w=0.3, h=0.45), chat=NO_BOX)
    # Streamer und Bildschirm gleichzeitig: mit Kamera-Einblendung immer geteilt, egal was die Redaktion vorschlägt
    assert layout.choose_layout("gameplay_crop", cam) == "split_facecam"
    assert layout.choose_layout("gameplay_blurpad", cam) == "split_facecam"


def test_split_gameplay_leaves_out_facecam_and_chat():
    # wie bei Tomo: Kamera unten links, Chat oben rechts → Gameplay rechts neben der Kamera, links vom Chat
    tomo = layout.Regions(facecam=layout.Box(found=True, x=0.02, y=0.55, w=0.3, h=0.45),
                          chat=layout.Box(found=True, x=0.77, y=0.15, w=0.22, h=0.3))
    x, y, w, h = layout.split_game_rect(tomo, 1080 / 1190)
    assert abs(x - 0.32) < 1e-9 and abs(x + w - 0.77) < 1e-9 and h == 1.0
    graph = rf.video_filter(rf.RenderSpec(src=None, start=0, end=1, layout="split_facecam", ass_path="a.ass", out=None,
                                          regions=tomo), 1920, 1080)
    crop_x = int(graph.split("[face];")[1].split("crop=")[1].split(",")[0].split(":")[2])
    assert crop_x >= int(0.32 * 1920) - 2  # unteres Panel beginnt rechts der Kamera


def test_full_cam_crop_centers_on_face():
    cam = layout.Regions(facecam=layout.Box(found=True, x=0.1, y=0.0, w=0.6, h=1.0), chat=NO_BOX)
    graph = rf.video_filter(rf.RenderSpec(src=None, start=0, end=1, layout="gameplay_crop", ass_path="a.ass", out=None,
                                          regions=cam), 1920, 1080)
    left = int(graph.split("crop=")[2].split(",")[0].split(":")[2])
    assert left == 464  # Gesichtsmitte 0,4 × 1920 = 768, minus halbe Ausschnittbreite 303, gerade gerundet


def test_chat_cut_out_of_gameplay():
    r = layout.Regions(facecam=layout.Box(found=False, x=0, y=0, w=0, h=0), chat=layout.Box(found=True, x=0.78, y=0.1, w=0.2, h=0.8))
    assert layout.gameplay_rect(r) == (0.0, 0.0, 0.78, 1.0)
    left = layout.Regions(facecam=r.facecam, chat=layout.Box(found=True, x=0.0, y=0.0, w=0.2, h=1.0))
    assert layout.gameplay_rect(left)[0] == 0.2


def test_render_candidate_end_to_end(conn, cfg, ff, tmp_path):
    cid = _candidate(conn, cfg, ff, tmp_path)
    with httpx.Client() as http:
        assert pipeline.process(conn, cfg, cid, LLM(conn, cfg, FakeClient([VIS_OK, decision()])), http) == "approved_for_render"
    facecam_reply = {"facecam": {"found": False, "x": 0, "y": 0, "w": 0, "h": 0},
                     "chat": {"found": True, "x": 0.8, "y": 0.05, "w": 0.18, "h": 0.9}}
    t = time.time()
    [clip_id] = render_jobs.render_candidate(conn, cfg, cid, LLM(conn, cfg, FakeClient([facecam_reply])))
    assert time.time() - t < 60
    clip = conn.execute("SELECT * FROM clips WHERE id = ?", (clip_id,)).fetchone()
    check = json.loads(clip["gate_json"])["render"]
    assert (check["width"], check["height"]) == (1080, 1920)
    assert abs(check["duration"] - 30) < 0.2 and abs(check["lufs"] - cfg.render.lufs) <= 1
    assert clip["language"] == "de" and clip["layout"] != "split_facecam"
    assert conn.execute("SELECT 1 FROM jobs WHERE kind = ?", (render_jobs.GATE_JOB,)).fetchone()
    assert "@bob · Twitch" in (cfg.data_path / "clips").rglob("*.ass").__next__().read_text()


def test_carousel_scene_and_texts():
    import xml.etree.ElementTree as ET

    from clips.carousel import render as carousel

    ET.fromstring(carousel.scene_svg())  # gültiges SVG
    page = carousel.page_html(carousel.TEXTS["de"], "<svg/>", "AAAA")
    assert "NOCH" in page and "Fan-Kanal" in page and "Credit für jeden Streamer" in page
    for t in carousel.TEXTS.values():
        assert "#gta6" in t.caption and "Rockstar" in t.caption


def test_video_meta_reports_portrait(cfg, tmp_path):
    from clips.core import tools
    from clips.core.telegram import video_meta

    try:
        ff = tools.ffmpeg(cfg)
    except tools.ToolError:
        pytest.skip("ffmpeg fehlt")
    src = tmp_path / "hoch.mp4"
    tools.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=red:size=108x192:rate=10:duration=3",
               "-c:v", "libx264", "-preset", "ultrafast", str(src)])
    meta = video_meta(cfg, src)
    assert (meta["width"], meta["height"], meta["duration"]) == (108, 192, 3) and meta["thumbnail"].exists()
