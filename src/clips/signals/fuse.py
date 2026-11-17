"""Signal-Fusion: z-normalisieren (gleitendes 20-Minuten-Fenster), gewichten, Spitzen finden, Kandidaten anlegen.

Gewichte aus config (viewer_clips 0,35 · chat 0,30 · audio 0,25 · asr 0,10). Fehlt ein Signal
(kein Mitschnitt → kein Audio, Kick → kein Chat), werden die übrigen Gewichte renormiert.
ASR fließt erst bei der Redaktion ein (nur auf Kandidatenfenstern).
"""

from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime

from clips.core.config import Config
from clips.core.db import iso, utcnow

CLIP_SIGMA_S = 6.0


@dataclass
class Peak:
    t: int
    score: float
    parts: dict[str, float]


def _rows(conn: sqlite3.Connection, stream_id: int, t0: int, t1: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT t, chat, chat_hype, audio FROM signal_seconds WHERE stream_id = ? AND t >= ? AND t < ? ORDER BY t",
        (stream_id, t0, t1),
    ).fetchall()


def build_series(conn: sqlite3.Connection, cfg: Config, stream_id: int, t0: int, t1: int) -> dict[str, list[float | None]]:
    n = t1 - t0
    lag = cfg.signals.chat_lag_s
    chat: list[float | None] = [None] * n
    hype: list[float | None] = [None] * n
    audio: list[float | None] = [None] * n
    have_chat = False
    for r in _rows(conn, stream_id, t0, t1 + lag):
        if r["chat"] is not None:
            i = r["t"] - lag - t0  # Chat reagiert verzögert → auf den Moment zurückschieben
            if 0 <= i < n:
                chat[i], hype[i] = r["chat"], r["chat_hype"] or 0
                have_chat = True
        if r["audio"] is not None and 0 <= r["t"] - t0 < n:
            audio[r["t"] - t0] = r["audio"]
    out: dict[str, list[float | None]] = {}
    if have_chat:
        out["chat_rate"] = _moving_sum([c or 0.0 for c in chat], 3)
        out["chat_hype"] = _moving_sum([h or 0.0 for h in hype], 3)
    if any(a is not None for a in audio):
        out["audio"] = audio
    clips = conn.execute(
        "SELECT moment_t, views FROM viewer_clips WHERE stream_id = ? AND moment_t >= ? AND moment_t < ?",
        (stream_id, t0 - 30, t1 + 30),
    ).fetchall()
    if clips:
        vc = [0.0] * n
        for c in clips:
            w = 1.0 + math.log1p(c["views"] or 0)
            center = c["moment_t"] - t0
            for i in range(max(0, int(center - 3 * CLIP_SIGMA_S)), min(n, int(center + 3 * CLIP_SIGMA_S) + 1)):
                vc[i] += w * math.exp(-0.5 * ((i - center) / CLIP_SIGMA_S) ** 2)
        out["viewer_clips"] = vc
    return out


def _moving_sum(values: list[float], k: int) -> list[float]:
    out, acc = [], 0.0
    for i, v in enumerate(values):
        acc += v
        if i >= k:
            acc -= values[i - k]
        out.append(acc)
    return out


def zscores(values: list[float | None], window: int, min_history: int, floor: float = 1.0) -> list[float]:
    """z-Wert jedes Punkts gegenüber den vorangehenden `window` Sekunden (fehlende Werte zählen nicht).

    `floor` ist die kleinste Streuung, damit ruhige Phasen (fast konstante Werte) nicht jede
    Kleinigkeit zur Spitze machen.
    """
    n = len(values)
    s = [0.0] * (n + 1)
    s2 = [0.0] * (n + 1)
    c = [0] * (n + 1)
    for i, v in enumerate(values):
        s[i + 1], s2[i + 1], c[i + 1] = s[i], s2[i], c[i]
        if v is not None:
            s[i + 1] += v
            s2[i + 1] += v * v
            c[i + 1] += 1
    out = [0.0] * n
    for i, v in enumerate(values):
        if v is None:
            continue
        lo = max(0, i - window)
        cnt = c[i] - c[lo]
        if cnt < min_history:
            continue
        mean = (s[i] - s[lo]) / cnt
        var = max((s2[i] - s2[lo]) / cnt - mean * mean, 0.0)
        std = max(math.sqrt(var), floor)
        out[i] = max(min((v - mean) / std, 8.0), -4.0)
    return out


def fuse(cfg: Config, series: dict[str, list[float | None]]) -> tuple[list[float], dict[str, list[float]]]:
    w = cfg.signals.weights
    win, hist = cfg.signals.zscore_window_s, cfg.signals.min_history_s
    z: dict[str, list[float]] = {}
    if "chat_rate" in series:
        zr = zscores(series["chat_rate"], win, hist)
        zh = zscores(series["chat_hype"], win, hist)
        z["chat"] = [0.4 * a + 0.6 * b for a, b in zip(zr, zh)]
    if "audio" in series:
        z["audio"] = zscores(series["audio"], win, hist)
    if "viewer_clips" in series:
        vc = series["viewer_clips"]
        z["viewer_clips"] = zscores(vc, win, hist, floor=0.5) if any(v for v in vc) else [0.0] * len(vc)
    present = {k: w.get(k, 0.0) for k in z if any(abs(x) > 0 for x in z[k])}
    total = sum(present.values())
    n = len(next(iter(series.values()))) if series else 0
    if not total:
        return [0.0] * n, z
    raw = [sum(present[k] * z[k][i] for k in present) / total for i in range(n)]
    smooth = [sum(raw[max(0, i - 2): i + 3]) / len(raw[max(0, i - 2): i + 3]) for i in range(n)]
    return smooth, z


def find_peaks(fused: list[float], min_score: float, min_gap: int, lo: int = 0, hi: int | None = None) -> list[int]:
    hi = len(fused) if hi is None else hi
    order = sorted(range(lo, hi), key=lambda i: fused[i], reverse=True)
    chosen: list[int] = []
    for i in order:
        if fused[i] < min_score:
            break
        if all(abs(i - j) >= min_gap for j in chosen):
            chosen.append(i)
    return chosen


def detect_range(conn: sqlite3.Connection, cfg: Config, stream_id: int, eval_from: int, eval_to: int,
                 min_score: float | None = None) -> list[Peak]:
    """Spitzen im Bereich [eval_from, eval_to) (Unix-Sekunden), mit Vorlauf für die Normalisierung."""
    t0 = eval_from - cfg.signals.zscore_window_s
    series = build_series(conn, cfg, stream_id, t0, eval_to)
    if not series:
        return []
    fused, z = fuse(cfg, series)
    idx = find_peaks(fused, cfg.signals.min_score if min_score is None else min_score, cfg.signals.min_peak_gap_s, eval_from - t0, eval_to - t0)
    return [Peak(t0 + i, round(fused[i], 3), {k: round(v[i], 2) for k, v in z.items()}) for i in idx]


def create_candidates(conn: sqlite3.Connection, cfg: Config, stream: sqlite3.Row, now: datetime | None = None) -> list[int]:
    """Neue Kandidaten der letzten 10 Minuten (abzüglich Verzögerung) für einen Stream."""
    now = now or utcnow()
    before, after = cfg.signals.window
    t_end = int(now.timestamp()) - cfg.signals.detect_delay_s - after
    started = int(datetime.fromisoformat(stream["started_at"].replace("Z", "+00:00")).timestamp())
    t_from = max(t_end - 600, started + cfg.signals.min_history_s)
    if t_end <= t_from:
        return []
    created = []
    for p in detect_range(conn, cfg, stream["id"], t_from, t_end):
        near = conn.execute(
            "SELECT 1 FROM candidates WHERE stream_id = ? AND abs(peak_t - ?) < ?",
            (stream["id"], p.t, cfg.signals.min_peak_gap_s),
        ).fetchone()
        if near:
            continue
        start = max(p.t + before, started)
        cur = conn.execute(
            "INSERT INTO candidates (stream_id, t_start, t_end, wall_start, signals_json, fused_score, status, "
            "peak_t, created_at) VALUES (?,?,?,?,?,?,'new',?,?)",
            (stream["id"], start, p.t + after, iso(datetime.fromtimestamp(start, UTC)),
             json.dumps(p.parts), p.score, p.t, iso(now)),
        )
        created.append(cur.lastrowid)
    return created
