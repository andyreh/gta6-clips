"""Renderer (M7): 1080×1920, 30 fps, H.264 High, AAC 160 kbit/s, Lautheit −14 LUFS (zwei Durchgänge).

Auf dem Mac rendert Apples Hardware-Encoder (h264_videotoolbox), sonst libx264.
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from clips.core import tools
from clips.core.config import Config
from clips.render.layout import Regions, facecam_rect, gameplay_rect, split_game_rect

OUT_W, OUT_H = 1080, 1920
WATERMARK_H, WATERMARK_Y = 120, 1480  # feste Höhe: breite Banner (Bobby) und kompakte Logos (JShock) bleiben lesbar
FACE_H = 730  # oberes Panel ≈ 38 %
GAME_H = OUT_H - FACE_H


@dataclass
class RenderSpec:
    src: Path
    start: float
    end: float
    layout: str
    ass_path: Path
    out: Path
    regions: Regions | None = None
    zoom_points: tuple[float, ...] = ()
    watermark: Path | None = None  # Pflicht-Wasserzeichen einer Kampagne (PNG mit Transparenz)


def _even(v: float) -> int:
    return max(2, int(v) // 2 * 2)


@lru_cache(maxsize=4)
def _has_videotoolbox(ffmpeg: str) -> bool:
    if sys.platform != "darwin":
        return False
    try:
        out = tools.run([ffmpeg, "-hide_banner", "-encoders"], 30).stdout
    except tools.ToolError:
        return False
    return "h264_videotoolbox" in out


def video_filter(spec: RenderSpec, src_w: int, src_h: int) -> str:
    gx, gy, gw, gh = gameplay_rect(spec.regions)
    gx, gy, gw, gh = _even(gx * src_w), _even(gy * src_h), _even(gw * src_w), _even(gh * src_h)
    gx, gy = min(gx, src_w - gw), min(gy, src_h - gh)
    base = f"[0:v]fps=30,crop={gw}:{gh}:{gx}:{gy}"
    if spec.layout == "split_facecam" and spec.regions and spec.regions.facecam.found:
        fx, fy, fw, fh = facecam_rect(spec.regions, OUT_W / FACE_H)
        fx, fy, fw, fh = _even(fx * src_w), _even(fy * src_h), _even(fw * src_w), _even(fh * src_h)
        sx, sy, sw, sh = split_game_rect(spec.regions, OUT_W / GAME_H)
        sx, sy, sw, sh = _even(sx * src_w), _even(sy * src_h), _even(sw * src_w), _even(sh * src_h)
        # Andy (18.11.): diese Fassung ist Standard – Bildschirm-Teil formatfüllend, mittig im Bereich ohne Kamera/Chat
        cw, ch = min(sw, _even(sh * OUT_W / GAME_H)), min(sh, _even(sw * GAME_H / OUT_W))
        cx, cy = min(sx + (sw - cw) // 2, src_w - cw), min(sy + (sh - ch) // 2, src_h - ch)
        graph = (f"[0:v]fps=30,crop={fw}:{fh}:{min(fx, src_w - fw)}:{min(fy, src_h - fh)},scale={OUT_W}:{FACE_H},setsar=1[face];"
                 f"[0:v]fps=30,crop={cw}:{ch}:{_even(cx)}:{_even(cy)},scale={OUT_W}:{GAME_H},setsar=1[game];"
                 f"[face][game]vstack=inputs=2[v0]")
    elif spec.layout == "gameplay_crop":
        cw = min(gw, _even(gh * 9 / 16))
        center = gw // 2
        if spec.regions and spec.regions.facecam.found:  # Kamera füllt das Bild: aufs Gesicht zentrieren
            f = spec.regions.facecam
            center = int((f.x + f.w / 2) * src_w) - gx
        left = _even(min(max(center - cw // 2, 0), gw - cw))
        graph = f"{base},crop={cw}:{gh}:{left}:0,scale={OUT_W}:{OUT_H},setsar=1[v0]"
    else:  # gameplay_blurpad
        graph = (f"{base},split=2[ga][gb];"
                 f"[ga]scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase,crop={OUT_W}:{OUT_H},"
                 f"boxblur=20:2,eq=brightness=-0.06[bg];"
                 f"[gb]scale={OUT_W}:-2,setsar=1[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[v0]")
    last = "v0"
    if spec.zoom_points:
        bumps = "+".join(f"0.12*max(0,1-abs(in/30-{p:.2f})/0.5)" for p in spec.zoom_points[:3])
        graph += (f";[v0]zoompan=z='1+{bumps}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:"
                  f"s={OUT_W}x{OUT_H}:fps=30[v1]")
        last = "v1"
    ass = str(spec.ass_path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    return graph + f";[{last}]ass=filename='{ass}',format=yuv420p[vout]"


def measure_loudness(cfg: Config, src: Path, start: float, dur: float) -> dict | None:
    proc = tools.run([tools.ffmpeg(cfg), "-hide_banner", "-nostats", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}",
                      "-i", str(src), "-vn", "-af", f"loudnorm=I={cfg.render.lufs}:TP=-1.5:LRA=11:print_format=json",
                      "-f", "null", "-"], 300)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr)
    return json.loads(m.group(0)) if m else None


def render(cfg: Config, spec: RenderSpec) -> Path:
    info = tools.probe(cfg, spec.src)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    has_audio = any(s["codec_type"] == "audio" for s in info["streams"])
    dur = spec.end - spec.start
    ff = tools.ffmpeg(cfg)
    args = [ff, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{spec.start:.3f}", "-t", f"{dur:.3f}", "-i", str(spec.src)]
    if has_audio:
        m = measure_loudness(cfg, spec.src, spec.start, dur)
        if m and m.get("input_i") not in (None, "-inf"):
            af = (f"loudnorm=I={cfg.render.lufs}:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
                  f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
        else:
            af = f"loudnorm=I={cfg.render.lufs}:TP=-1.5:LRA=11"
        audio_graph = f";[0:a]{af},aresample=48000[aout]"
    else:
        args += ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        audio_graph = ";[1:a]anull[aout]"
    graph = video_filter(spec, int(v["width"]), int(v["height"]))
    if spec.watermark and Path(spec.watermark).exists():
        idx = 1 if has_audio else 2
        args += ["-loop", "1", "-t", f"{dur:.3f}", "-i", str(spec.watermark)]
        # unten mittig über der App-Leiste, unter den Untertiteln; gut lesbar auf dem Handy
        graph = graph.replace("format=yuv420p[vout]", "format=yuv420p[vpre]") + (
            f";[{idx}:v]scale=-1:{WATERMARK_H}[wm];[vpre][wm]overlay=(W-w)/2:{WATERMARK_Y},format=yuv420p[vout]")
    graph += audio_graph
    if _has_videotoolbox(ff):
        venc = ["-c:v", "h264_videotoolbox", "-profile:v", "high", "-b:v", "8M", "-maxrate", "10M",
                "-bufsize", "16M", "-allow_sw", "1"]
    else:
        venc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-profile:v", "high"]
    spec.out.parent.mkdir(parents=True, exist_ok=True)
    tools.run(args + ["-filter_complex", graph, "-map", "[vout]", "-map", "[aout]", *venc, "-r", "30",
                      "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", "-t", f"{dur:.3f}",
                      str(spec.out)], 600)
    return spec.out


def verify(cfg: Config, path: Path) -> dict:
    """ffprobe-Prüfung: Auflösung, Länge, Lautheit (integriert, LUFS)."""
    info = tools.probe(cfg, path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    proc = tools.run([tools.ffmpeg(cfg), "-hide_banner", "-nostats", "-i", str(path), "-vn",
                      "-af", "ebur128", "-f", "null", "-"], 300)
    m = re.findall(r"I:\s*(-?[\d.]+) LUFS", proc.stderr)
    return {"width": int(v["width"]), "height": int(v["height"]), "duration": float(info["format"]["duration"]),
            "lufs": float(m[-1]) if m else None, "codec": v.get("codec_name"), "profile": v.get("profile")}
