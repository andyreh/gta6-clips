"""Karussell anlegen, per Telegram zur Freigabe schicken und die Entscheidung festhalten."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from telegram import Bot, InputMediaPhoto

from clips.carousel import render
from clips.core import jobs
from clips.core.audit import audit
from clips.core.config import Config
from clips.core.db import iso, utcnow
from clips.core.telegram import keyboard

ACTOR = "andy"


def create(conn: sqlite3.Connection, cfg: Config, slug: str, lang: str, texts: render.Texts | None = None,
           seed: int = 19) -> int:
    out = cfg.data_path / "carousels" / f"{slug}-{lang}"
    render.render(cfg, lang, out, texts, seed)
    return conn.execute(
        "INSERT INTO carousels (slug, lang, dir, caption, created_at) VALUES (?,?,?,?,?)",
        (slug, lang, str(out), (out / "caption.txt").read_text(encoding="utf-8"), iso(utcnow())),
    ).lastrowid


def slides(row: sqlite3.Row) -> list[Path]:
    return sorted(Path(row["dir"]).glob("slide-*.jpg"))


async def send(conn: sqlite3.Connection, token: str, chat_id: int, carousel_id: int) -> None:
    row = conn.execute("SELECT * FROM carousels WHERE id = ?", (carousel_id,)).fetchone()
    files = [p.open("rb") for p in slides(row)]
    try:
        async with Bot(token) as bot:
            await bot.send_media_group(chat_id=chat_id, media=[InputMediaPhoto(f) for f in files],
                                       read_timeout=120, write_timeout=120)
            await bot.send_message(
                chat_id=chat_id,
                text=f"Karussell #{carousel_id} ({row['lang'].upper()}), Caption:\n\n{row['caption']}\n\n"
                     "Freigeben oder ablehnen. Änderungswünsche bitte im Chat mit Claude, nicht hier.",
                reply_markup=keyboard([("Freigeben", f"approve:carousel:{carousel_id}"),
                                       ("Ablehnen", f"reject:carousel:{carousel_id}")]))
    finally:
        for f in files:
            f.close()


def decide(conn: sqlite3.Connection, carousel_id: int, action: str) -> str:
    row = conn.execute("SELECT * FROM carousels WHERE id = ?", (carousel_id,)).fetchone()
    if row is None:
        return f"Karussell #{carousel_id} nicht gefunden."
    if row["status"] != "review":
        return f"Karussell #{carousel_id} ist schon entschieden ({row['status']})."
    status = "approved" if action == "approve" else "rejected"
    conn.execute("UPDATE carousels SET status = ?, decided_at = ? WHERE id = ?", (status, iso(utcnow()), carousel_id))
    audit(conn, ACTOR, f"carousel.{action}", f"carousel:{carousel_id}", status)
    if status == "approved":
        jobs.enqueue(conn, "carousel.publish", {"carousel_id": carousel_id})  # wartet selbst die Ruhezeit ab
        return (f"Karussell #{carousel_id} freigegeben. Es geht auf die Konten in {row['lang'].upper()} raus, "
                "sobald keine Ruhezeit ist (nur bei echtem Posten).")
    return f"Karussell #{carousel_id} abgelehnt. Sag Claude im Chat, was anders werden soll."
