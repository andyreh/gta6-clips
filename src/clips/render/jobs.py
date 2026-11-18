"""Render-Job: freigegebener Kandidat → fertiger 9:16-Clip (je Sprachvariante) → Gate-Auftrag."""

from __future__ import annotations

import asyncio
import json
import random
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from clips.core import jobs
from clips.core.audit import audit
from clips.core.config import Config
from clips.core.db import iso
from clips.core.kinds import GATE_JOB
from clips.editor import media as cmedia
from clips.editor.llm import LLM, BudgetExceeded
from clips.editor.pipeline import RENDER_JOB, permitted
from clips.render import captions, layout
from clips.render import ffmpeg as rf

STYLE_KEYS = tuple(captions.STYLES)


def render_candidate(conn: sqlite3.Connection, cfg: Config, cid: int, llm: LLM | None) -> list[int]:
    cand = conn.execute("SELECT * FROM candidates WHERE id = ?", (cid,)).fetchone()
    if cand is None or cand["status"] != "approved_for_render":
        return []
    stream = conn.execute("SELECT * FROM streams WHERE id = ?", (cand["stream_id"],)).fetchone()
    streamer = conn.execute("SELECT * FROM streamers WHERE id = ?", (stream["streamer_id"],)).fetchone()
    chief = json.loads(cand["chief_json"])
    fix = chief["_checked"]
    recorded_at = datetime.fromtimestamp(cand["t_start"], UTC)
    allowed = permitted(conn, cfg, stream, recorded_at)
    if not allowed:
        conn.execute("UPDATE candidates SET status = 'rejected_rights', reject_reason = 'Erlaubnis vor dem Rendern weggefallen' "
                     "WHERE id = ?", (cid,))
        return []
    video = cmedia.work_dir(cfg) / f"cand-{cid}.mp4"
    if not video.exists():
        video = cmedia.acquire(conn, cfg, cand, stream)

    regions = None
    if llm is not None:
        try:
            shots = cmedia.frames(cfg, video)
            mid = next((b for label, b in shots if label.startswith("Mitte")), shots[0][1])  # Bild aus dem Clip selbst
            regions = layout.detect_regions(conn, cfg, llm, streamer["id"], mid,
                                            scene=f"{stream['id']}:{int(cand['t_start'] // 300)}")
        except BudgetExceeded:
            regions = None
    rnd = random.Random(cid)
    chosen_layout = layout.choose_layout(chief.get("layout_empfehlung"), regions, cid)
    style = rnd.choice([s for s in cfg.render.caption_styles if s in STYLE_KEYS] or ["a"])
    hook_pos = rnd.choices(["top", "center"], weights=[0.7, 0.3])[0]
    transcript = json.loads(cand["transcript_json"]) if cand["transcript_json"] else None
    words = captions.words_in_clip(transcript, fix["start"], fix["ende"])
    duration = fix["ende"] - fix["start"]

    created = []
    original = fix["languages"][0]
    for lang in fix["languages"]:
        if lang != original:
            continue  # Übersetzte Varianten folgen später (nur mit translation_allowed); siehe DECISIONS
        dec = next(v for (t, l), v in allowed.items() if l == lang)
        rules = dec.rules
        credit = (rules.credit_text or streamer["credit_handle"] or f"@{streamer['login']}")
        credit = f"{credit} · {stream['platform'].title()}"
        ad = None  # Andy (18.11.): kein Werbe-Label im Bild; gekennzeichnet wird in der Caption bzw. per Plattform-Schalter
        day = datetime.now(UTC).strftime("%Y-%m-%d")
        out = cfg.data_path / "clips" / day / f"c{cid}-{lang}.mp4"
        ass = out.with_suffix(".ass")
        ass.parent.mkdir(parents=True, exist_ok=True)
        ass.write_text(captions.build_ass(
            duration=duration, hook=chief["hook_text"], credit=credit, style=style, words=words,
            context_line=chief.get("kontextzeile"), ad_label=ad, hook_position=hook_pos), encoding="utf-8")
        wm = conn.execute("SELECT watermark_path FROM campaigns WHERE id = ?", (rules.campaign_id,)).fetchone() \
            if rules.campaign_id else None
        rf.render(cfg, rf.RenderSpec(src=video, start=fix["start"], end=fix["ende"], layout=chosen_layout, ass_path=ass,
                                     out=out, regions=regions, watermark=Path(wm[0]) if wm and wm[0] else None,
                                     zoom_points=tuple(z for z in chief.get("zoom_punkte", [])
                                                                                  if 0 < z - fix["start"] < duration)))
        check = rf.verify(cfg, out)
        clip_id = conn.execute(
            "INSERT INTO clips (candidate_id, permission_id, variant, language, file_path, duration, layout, caption_style, "
            "hook_text, gate_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (cid, dec.permission_id, f"{chosen_layout}/{style}/{hook_pos}", lang, str(out), check["duration"],
             chosen_layout, style, chief["hook_text"], json.dumps({"render": check}), iso(datetime.now(UTC))),
        ).lastrowid
        audit(conn, "render", "render.clip", f"clip:{clip_id}", "rendered", details=check)
        jobs.enqueue(conn, GATE_JOB, {"clip_id": clip_id})
        created.append(clip_id)
    conn.execute("UPDATE candidates SET status = 'rendered' WHERE id = ?", (cid,))
    return created


def make_handlers(conn: sqlite3.Connection, cfg: Config) -> dict[str, jobs.Handler]:
    state: dict = {"llm": None}

    async def handler(payload: dict) -> None:
        if state["llm"] is None:
            state["llm"] = LLM(conn, cfg)
        await asyncio.to_thread(render_candidate, conn, cfg, int(payload["candidate_id"]), state["llm"])

    return {RENDER_JOB: handler}

