"""Bild-Karussell als nahtloses Panorama: eine 5400×1350-Szene, in fünf 1080×1350-Bilder geschnitten (Instagram 4:5).

Gestaltet als flache Vektorgrafik mit Filmkorn statt generiertem Bild: Sonnenuntergang, Skyline, Palmen und eine
Neonlinie laufen über die Bildgrenzen, damit sich das Wischen wie ein Bild anfühlt. Gerendert mit Headless-Chrome.
"""

from __future__ import annotations

import base64
import html
import json
import math
import random
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from clips.core import tools
from clips.core.config import ROOT, Config

W, H, SLIDES = 5400, 1350, 5
SLIDE_W = W // SLIDES
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
LOGO = ROOT / "assets" / "branding" / "logo.png"


@dataclass(frozen=True)
class Texts:
    tag: str
    countdown_pre: str
    countdown_big: str
    countdown_post: str
    swipe: str
    intro_head: str
    intro_body: str
    expect_head: str
    expect: tuple[str, str, str, str]
    fair_head: str
    fair: tuple[str, str, str, str]
    cta_head: str
    cta_sub: str
    cta_pill: str
    disclaimer: str
    caption: str
    icons: tuple[str, str] = ("▶", "✓")  # Symbole der beiden Listen-Folien


TEXTS = {
    "de": Texts(
        tag="GTA VI · 19.11.2026",
        countdown_pre="NOCH", countdown_big="1 TAG", countdown_post="bis Leonida ruft.",
        swipe="wischen",
        intro_head="UND WIR SIND BEREIT.",
        intro_body="Die verrücktesten GTA-6-Momente aus Livestreams. Jeden Tag, kurz und auf den Punkt.",
        expect_head="WAS DICH ERWARTET",
        expect=("Fails & Physik-Chaos", "Lachflashs der Streamer", "Verfolgungsjagden", "Easter Eggs"),
        fair_head="FAIR GECLIPPT",
        fair=("Keine Story-Spoiler", "Keine Cutscenes", "Credit für jeden Streamer", "Clip weg auf Zuruf"),
        cta_head="FOLG UNS", cta_sub="und verpass keinen Moment.", cta_pill="Ab morgen täglich neue Clips",
        disclaimer="Fan-Kanal · nicht mit Rockstar Games verbunden",
        caption=(
            "Noch 1 Tag bis GTA 6 🌴\n\n"
            "Ab morgen zeigen wir hier jeden Tag die verrücktesten Momente aus GTA-6-Streams: Fails, Lachflashs, "
            "Verfolgungsjagden. Mit Credit für jeden Streamer und ohne Story-Spoiler.\n\n"
            "Folg uns, damit du nichts verpasst. Welcher Streamer muss als Erstes in die Clips? 👇\n\n"
            "Fan-Kanal, nicht mit Rockstar Games verbunden.\n\n"
            "#gta6 #gtavi #gta6clips #leonida #vicecity #gaming #twitchclips #gamingdeutschland #rockstargames"
        ),
    ),
    "en": Texts(
        tag="GTA VI · NOV 19 2026",
        countdown_pre="ONLY", countdown_big="1 DAY", countdown_post="until Leonida calls.",
        swipe="swipe",
        intro_head="AND WE ARE READY.",
        intro_body="The wildest GTA 6 moments from livestreams. Every day, short and to the point.",
        expect_head="WHAT TO EXPECT",
        expect=("Fails & physics chaos", "Streamer meltdowns", "Wild chases", "Easter eggs"),
        fair_head="CLIPPED FAIRLY",
        fair=("No story spoilers", "No cutscenes", "Credit to every streamer", "Removed on request"),
        cta_head="FOLLOW US", cta_sub="and never miss a moment.", cta_pill="New clips daily from tomorrow",
        disclaimer="Fan channel · not affiliated with Rockstar Games",
        caption=(
            "1 day left until GTA 6 🌴\n\n"
            "Starting tomorrow we post the wildest moments from GTA 6 streams every day: fails, meltdowns, chases. "
            "Always credited, never spoiling the story.\n\n"
            "Follow so you don't miss a thing. Which streamer should we clip first? 👇\n\n"
            "Fan channel, not affiliated with Rockstar Games.\n\n"
            "#gta6 #gtavi #gta6clips #leonida #vicecity #gaming #twitchclips #gamingclips #rockstargames"
        ),
    ),
}


# ---------------------------------------------------------------- Szene (SVG)


def _palm(x: float, base_y: float, height: float, lean: float, rng: random.Random, color: str) -> str:
    """Palmen-Silhouette: geschwungener Stamm, Wedel als gebogene Blätter."""
    top_x, top_y = x + lean, base_y - height
    trunk = (f'<path d="M{x - 16},{base_y} Q{x + lean * 0.35 - 10},{base_y - height * 0.55} {top_x - 5},{top_y} '
             f'L{top_x + 5},{top_y} Q{x + lean * 0.35 + 12},{base_y - height * 0.55} {x + 16},{base_y} Z" fill="{color}"/>')
    # Ringe am Stamm
    rings = "".join(
        f'<path d="M{x + lean * t * t - 14 + 2 * t},{base_y - height * t} l{26 - 4 * t},-4" stroke="#00000033" stroke-width="3"/>'
        for t in [i / 14 for i in range(1, 14)])
    fronds = []
    for i in range(9):
        ang = -170 + i * 40 + rng.uniform(-10, 10)
        length = rng.uniform(170, 240)
        droop = rng.uniform(60, 110)
        a = math.radians(ang)
        ex, ey = top_x + math.cos(a) * length, top_y + math.sin(a) * length * 0.45 + droop
        cx, cy = top_x + math.cos(a) * length * 0.5, top_y + math.sin(a) * length * 0.5 - 40
        w = 26
        fronds.append(
            f'<path d="M{top_x},{top_y} Q{cx},{cy - w} {ex},{ey} Q{cx},{cy + w} {top_x},{top_y} Z" fill="{color}"/>')
        # Fiederung: kurze Zacken entlang der Unterseite
        for k in range(1, 7):
            t = k / 7
            px = (1 - t) ** 2 * top_x + 2 * (1 - t) * t * cx + t * t * ex
            py = (1 - t) ** 2 * top_y + 2 * (1 - t) * t * (cy + w * 0.6) + t * t * ey
            fronds.append(f'<path d="M{px},{py} l{rng.uniform(-14, 14)},{rng.uniform(26, 40)} l10,-22 Z" fill="{color}"/>')
    return f'<g>{trunk}{rings}{"".join(fronds)}</g>'


def _skyline(rng: random.Random, x0: int, x1: int, horizon: int) -> str:
    out, windows = [], []
    x = x0
    while x < x1:
        bw = rng.choice([60, 80, 90, 110, 140, 170])
        # hinter den Listen (Bild 3 und 4) niedrig halten, rechts darf die Stadt hoch werden
        bh = rng.choice([100, 150, 200, 250, 290, 320] if x < 4320 else [180, 260, 340, 420, 480])
        top = horizon - bh
        out.append(f'<rect x="{x}" y="{top:.0f}" width="{bw}" height="{bh:.0f}" fill="#1a0f33"/>')
        if bh > 300 and rng.random() < 0.4:  # Antenne
            out.append(f'<rect x="{x + bw / 2 - 2}" y="{top - 70:.0f}" width="4" height="70" fill="#1a0f33"/>')
            out.append(f'<circle cx="{x + bw / 2}" cy="{top - 72:.0f}" r="5" fill="#ff3d7f"/>')
        for wy in range(int(top) + 18, horizon - 16, 26):
            for wx in range(x + 10, x + bw - 14, 22):
                if rng.random() < 0.2:
                    c = rng.choice(["#ffcf70", "#ffb04d", "#ff8fb1", "#9fd8ff"])
                    windows.append(f'<rect x="{wx}" y="{wy}" width="9" height="12" fill="{c}" opacity="{rng.uniform(0.55, 0.95):.2f}"/>')
        x += bw + rng.choice([0, 0, 8, 20])
    return "".join(out) + "".join(windows)


def scene_svg(seed: int = 19) -> str:
    rng = random.Random(seed)
    horizon = 1010
    sun_x, sun_y, sun_r = 1080, 905, 330
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">', """
<defs>
  <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#140a33"/><stop offset="0.35" stop-color="#3b1366"/>
    <stop offset="0.58" stop-color="#9c2a83"/><stop offset="0.72" stop-color="#ef4a73"/>
    <stop offset="0.80" stop-color="#ff8a3d"/><stop offset="1" stop-color="#ffb347"/>
  </linearGradient>
  <linearGradient id="dusk" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="#140a33" stop-opacity="0.25"/><stop offset="0.2" stop-color="#140a33" stop-opacity="0"/>
    <stop offset="0.55" stop-color="#140a33" stop-opacity="0.15"/><stop offset="1" stop-color="#0b0b2e" stop-opacity="0.75"/>
  </linearGradient>
  <linearGradient id="sun" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#ffe36b"/><stop offset="0.5" stop-color="#ff9a3c"/><stop offset="1" stop-color="#ff3d7f"/>
  </linearGradient>
  <linearGradient id="sea" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#4a1a6e"/><stop offset="1" stop-color="#120a2a"/>
  </linearGradient>
  <filter id="glow" x="-20%" y="-200%" width="140%" height="500%"><feGaussianBlur stdDeviation="10"/></filter>
  <filter id="grain"><feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="7"/>
    <feColorMatrix type="saturate" values="0"/></filter>
</defs>""",
             f'<rect width="{W}" height="{H}" fill="url(#sky)"/>',
             f'<rect width="{W}" height="{H}" fill="url(#dusk)"/>']
    # Sterne im Nachthimmel rechts
    for _ in range(140):
        sx = rng.uniform(2600, W)
        sy = rng.uniform(20, 560) * (1 - (W - sx) / (W * 1.4))
        parts.append(f'<circle cx="{sx:.0f}" cy="{sy:.0f}" r="{rng.uniform(1, 2.6):.1f}" fill="#fff" opacity="{rng.uniform(0.3, 0.9):.2f}"/>')
    # Sonne mit Streifen
    parts.append(f'<circle cx="{sun_x}" cy="{sun_y}" r="{sun_r + 40}" fill="#ff7a45" opacity="0.25" filter="url(#glow)"/>')
    stripes = "".join(f'<rect x="{sun_x - sun_r}" y="{sun_y + k * 34}" width="{2 * sun_r}" height="{6 + k * 3}" fill="#000"/>'
                      for k in range(0, 9))
    parts.append(f'<mask id="sunmask"><rect width="{W}" height="{H}" fill="#fff"/>{stripes}</mask>')
    parts.append(f'<circle cx="{sun_x}" cy="{sun_y}" r="{sun_r}" fill="url(#sun)" mask="url(#sunmask)"/>')
    # Wolkenbänder über alle Bilder
    for _ in range(26):
        cx, cy = rng.uniform(-200, W), rng.uniform(380, 820)
        cw, ch = rng.uniform(260, 900), rng.uniform(10, 26)
        col = rng.choice(["#ff6f91", "#ff9a5a", "#c64d9e", "#7c3aa8"])
        parts.append(f'<rect x="{cx:.0f}" y="{cy:.0f}" width="{cw:.0f}" height="{ch:.0f}" rx="{ch / 2:.0f}" fill="{col}" opacity="{rng.uniform(0.25, 0.55):.2f}"/>')
    # Skyline rechts, entfernte Inseln links
    parts.append(f'<path d="M0,{horizon} L0,{horizon - 40} Q300,{horizon - 90} 620,{horizon - 30} L760,{horizon} Z" fill="#2a1240"/>')
    parts.append(_skyline(rng, 2300, W + 40, horizon))
    # Brücke im rechten Drittel
    parts.append(f'<rect x="1700" y="{horizon - 70}" width="1500" height="10" fill="#1a0f33"/>')
    parts.append("".join(f'<rect x="{x}" y="{horizon - 70}" width="12" height="70" fill="#1a0f33"/>' for x in range(1720, 3200, 120)))
    parts.append("".join(f'<circle cx="{x}" cy="{horizon - 76}" r="4" fill="#ffcf70"/>' for x in range(1760, 3200, 60)))
    # Meer mit Spiegelungen
    parts.append(f'<rect x="0" y="{horizon}" width="{W}" height="{H - horizon}" fill="url(#sea)"/>')
    for k in range(18):
        y = horizon + 12 + k * 17
        spread = 120 + k * 26
        parts.append(f'<rect x="{sun_x - spread}" y="{y}" width="{2 * spread}" height="{4 + k // 4}" rx="3" fill="#ff8a3d" opacity="{0.85 - k * 0.04:.2f}"/>')
    for _ in range(140):
        x, y = rng.uniform(0, W), rng.uniform(horizon + 10, H - 140)
        parts.append(f'<rect x="{x:.0f}" y="{y:.0f}" width="{rng.uniform(40, 180):.0f}" height="3" rx="2" fill="{rng.choice(["#ff6f91", "#c64d9e", "#ffcf70"])}" opacity="{rng.uniform(0.15, 0.45):.2f}"/>')
    # Strandstraße mit Neonlinie über alle Bilder
    road_y = H - 120
    parts.append(f'<rect x="0" y="{road_y}" width="{W}" height="120" fill="#0d0820"/>')
    parts.append(f'<rect x="0" y="{road_y - 4}" width="{W}" height="8" fill="#ff2e88" filter="url(#glow)"/>')
    parts.append(f'<rect x="0" y="{road_y - 3}" width="{W}" height="5" fill="#ff5fa8"/>')
    parts.append("".join(f'<rect x="{x}" y="{road_y + 56}" width="70" height="7" fill="#ffcf70" opacity="0.8"/>' for x in range(20, W, 150)))
    # Palmen, bewusst über Bildgrenzen
    for x, h, lean in [(70, 880, 60), (1010, 640, -40), (2150, 760, 70), (3270, 560, -30), (4330, 900, -80), (5330, 700, -50)]:
        parts.append(_palm(x, road_y + 6, h, lean, rng, "#0d0820"))
    # Filmkorn
    parts.append(f'<rect width="{W}" height="{H}" filter="url(#grain)" opacity="0.10" style="mix-blend-mode:overlay"/>')
    parts.append("</svg>")
    return "".join(parts)


# ---------------------------------------------------------------- Text (HTML)


def page_html(t: Texts, scene: str, logo_b64: str) -> str:
    e = html.escape

    def rows(items: tuple[str, ...], icon: str) -> str:
        return "".join(f'<div class="row"><span class="ic">{icon}</span>{e(s)}</div>' for s in items)

    def slide(i: int) -> str:
        return f"left:{i * SLIDE_W}px"

    return f"""<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Anton&family=Inter:wght@500;700;800&family=Permanent+Marker&display=block" rel="stylesheet">
<style>
  html,body{{margin:0;padding:0;width:{W}px;height:{H}px;overflow:hidden;background:#140a33}}
  .scene{{position:absolute;inset:0}}
  .s{{position:absolute;top:0;width:{SLIDE_W}px;height:{H}px;box-sizing:border-box;padding:110px 90px;color:#fff;
      font-family:Inter,sans-serif}}
  .tag{{display:inline-block;font:800 34px Inter;letter-spacing:6px;padding:12px 24px;border:3px solid #ff5fa8;
        border-radius:999px;color:#ffe9f3;background:#140a3366}}
  .anton{{font-family:Anton,sans-serif;text-transform:uppercase;line-height:.92;letter-spacing:2px}}
  .shadow{{text-shadow:0 6px 0 #140a33,0 0 40px #140a33aa}}
  .pre{{font-size:170px;margin-top:70px}}
  .big{{font-size:330px;background:linear-gradient(180deg,#ffe36b 0%,#ff9a3c 45%,#ff3d7f 100%);
        -webkit-background-clip:text;background-clip:text;color:transparent;
        filter:drop-shadow(0 8px 0 #140a33) drop-shadow(0 0 30px #ff3d7f88)}}
  .marker{{font-family:'Permanent Marker',cursive;color:#ff5fa8;text-shadow:0 4px 0 #140a33}}
  .post{{font-size:78px;margin-top:20px;transform:rotate(-3deg);transform-origin:left}}
  .swipe{{position:absolute;right:80px;bottom:190px;font:800 34px Inter;letter-spacing:8px;text-transform:uppercase;
          color:#fff;opacity:.9}}
  .swipe b{{font-size:60px;vertical-align:middle;margin-left:14px;color:#ff5fa8}}
  .h2{{font-size:118px}}
  .body{{font:700 52px/1.3 Inter;max-width:880px;margin-top:40px;text-shadow:0 3px 18px #140a33}}
  .logo{{width:430px;height:430px;border-radius:50%;display:block;margin:0 auto 50px;
         box-shadow:0 0 0 8px #ff2e8855,0 20px 60px #140a33cc}}
  .row{{font:800 56px Inter;margin-top:34px;display:flex;align-items:center;text-shadow:0 3px 16px #140a33}}
  .ic{{display:inline-flex;align-items:center;justify-content:center;width:84px;height:84px;margin-right:30px;
       border-radius:22px;background:#ff2e88;box-shadow:0 0 30px #ff2e88aa;font-size:46px;flex:none}}
  .ic.ok{{background:#2ee6a6;box-shadow:0 0 30px #2ee6a6aa;color:#140a33}}
  .ctahead{{font-size:205px;margin-top:40px;white-space:nowrap}}
  .ctasub{{font-size:84px;margin-top:10px;transform:rotate(-3deg);transform-origin:left}}
  .pill{{display:inline-block;margin-top:70px;font:800 46px Inter;padding:26px 44px;border-radius:999px;
         background:linear-gradient(90deg,#ff9a3c,#ff2e88);box-shadow:0 10px 40px #ff2e8877}}
  .mini{{position:absolute;right:90px;bottom:215px;width:150px;height:150px;border-radius:50%;box-shadow:0 0 0 5px #ff2e8866}}
  .disc{{position:absolute;left:90px;right:90px;bottom:150px;font:600 28px Inter;opacity:.85;text-align:center}}
  .num{{position:absolute;right:70px;top:70px;font:800 28px Inter;opacity:.7;letter-spacing:4px}}
</style></head><body>
<div class="scene">{scene}</div>
<div class="s" style="{slide(0)}">
  <span class="tag">{e(t.tag)}</span>
  <div class="anton pre shadow">{e(t.countdown_pre)}</div>
  <div class="anton big">{e(t.countdown_big)}</div>
  <div class="marker post">{e(t.countdown_post)}</div>
  <div class="swipe">{e(t.swipe)}<b>→</b></div>
</div>
<div class="s" style="{slide(1)};text-align:center;padding-top:150px">
  <img class="logo" src="data:image/png;base64,{logo_b64}">
  <div class="anton h2 shadow">{e(t.intro_head)}</div>
  <div class="body" style="margin-left:auto;margin-right:auto">{e(t.intro_body)}</div>
</div>
<div class="s" style="{slide(2)};padding-top:150px">
  <div class="anton h2 shadow">{e(t.expect_head)}</div>
  <div style="margin-top:40px">{rows(t.expect, t.icons[0])}</div>
</div>
<div class="s" style="{slide(3)};padding-top:150px">
  <div class="anton h2 shadow">{e(t.fair_head)}</div>
  <div style="margin-top:40px">{rows(t.fair, t.icons[1]).replace('class="ic"', 'class="ic ok"')}</div>
</div>
<div class="s" style="{slide(4)}">
  <div class="anton ctahead shadow">{e(t.cta_head)}</div>
  <div class="marker ctasub">{e(t.cta_sub)}</div>
  <div class="pill">{e(t.cta_pill)}</div>
  <img class="mini" src="data:image/png;base64,{logo_b64}">
  <div class="disc">{e(t.disclaimer)}</div>
</div>
</body></html>"""


# ---------------------------------------------------------------- Ausgabe


def render(cfg: Config, lang: str, out_dir: Path, texts: Texts | None = None, seed: int = 19) -> list[Path]:
    """Rendert das Panorama und schneidet es in SLIDES JPGs. Gibt die Bildpfade zurück.

    Ohne `texts` das Launch-Karussell; der Themenradar gibt eigene Texte und eine andere Szene (`seed`) mit."""
    if not CHROME.exists():
        raise RuntimeError("Google Chrome fehlt (für das Rendern nötig)")
    t = texts or TEXTS[lang]
    out_dir.mkdir(parents=True, exist_ok=True)
    logo = LOGO.read_bytes()
    page = out_dir / "panorama.html"
    page.write_text(page_html(t, scene_svg(seed), base64.b64encode(logo).decode()), encoding="utf-8")
    pano = out_dir / "panorama.png"
    profile = Path(tempfile.mkdtemp(prefix="carousel-chrome-"))
    try:
        subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                        f"--user-data-dir={profile}", f"--window-size={W},{H}", "--force-device-scale-factor=1",
                        "--virtual-time-budget=8000", f"--screenshot={pano}", page.as_uri()],
                       check=True, capture_output=True, timeout=120)
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    slides = []
    for i in range(SLIDES):
        p = out_dir / f"slide-{i + 1}.jpg"
        tools.run([tools.ffmpeg(cfg), "-hide_banner", "-loglevel", "error", "-y", "-i", str(pano),
                   "-vf", f"crop={SLIDE_W}:{H}:{i * SLIDE_W}:0", "-q:v", "2", str(p)])
        slides.append(p)
    (out_dir / "caption.txt").write_text(t.caption, encoding="utf-8")
    (out_dir / "meta.json").write_text(json.dumps({"lang": lang, "slides": [s.name for s in slides]}), encoding="utf-8")
    return slides
