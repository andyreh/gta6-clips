"""Telegram-Bot: Befehle, Freigabe-Knöpfe, Tagesbericht.

Der Bot reagiert ausschließlich auf den Chat in TELEGRAM_CHAT_ID; alles andere wird ignoriert.
Die Logik steckt in reinen Funktionen (`handle_command`, `handle_callback`), damit sie testbar ist.
"""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import TelegramError
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from clips.core import flags, jobs, tools
from clips.core.audit import audit
from clips.core.config import Config
from clips.core.db import iso, utcnow
from clips.core.kinds import MODE_AUTO_FLAG, PUBLISH_JOB
from clips.core.status import daily_report_text, rights_text, status_text
from clips.campaigns import extract as campaign_extract
from clips.editor.llm import LLM
from clips.rights import consent, registry

log = logging.getLogger(__name__)

ACTOR = "andy:telegram"
RELEASE_STOP = "release_stop"

HELP = (
    "/status – Zustand\n/pause – Posts anhalten\n/resume – weitermachen\n"
    "/stop – Notbremse (sofort alles anhalten, überlebt Neustarts)\n/rights – Erlaubnisse\n"
    "/auto – Automatik (ohne Freigabe)\n/review – Freigabe-Modus\n"
    "Zusage eines Streamers: Screenshot schicken mit Bildunterschrift „zusage twitch:<kanal>“"
)


# ---------------------------------------------------------------- reine Logik


def handle_command(conn: sqlite3.Connection, cfg: Config, command: str) -> tuple[str, list[tuple[str, str]]]:
    """Gibt (Antworttext, Knöpfe als (Beschriftung, callback_data)) zurück."""
    if command == "stop":
        flags.emergency_stop(conn, ACTOR)
        return "NOTBREMSE AKTIV. Es wird nichts mehr gepostet, auch nicht nach einem Neustart.", []
    if command == "pause":
        flags.pause(conn, ACTOR)
        return "Pausiert. /resume zum Fortsetzen.", []
    if command == "resume":
        if flags.is_set(conn, flags.STOP):
            return "Die Notbremse ist aktiv. Wirklich lösen?", [("Notbremse lösen", RELEASE_STOP)]
        flags.resume(conn, ACTOR)
        return "Fortgesetzt. Posten ist wieder erlaubt.", []
    if command == "auto":
        flags.set_flag(conn, MODE_AUTO_FLAG, True, ACTOR)
        return "Automatik an: Clips, die das Gate bestehen, werden ohne Rückfrage gepostet. Zurück mit /review.", []
    if command == "review":
        flags.set_flag(conn, MODE_AUTO_FLAG, False, ACTOR)
        return "Freigabe-Modus an: jeder Clip kommt vorher zu dir.", []
    if command == "status":
        return status_text(conn, cfg), []
    if command == "rights":
        return rights_text(conn), []
    if command in ("start", "help"):
        return HELP, []
    return f"Unbekannter Befehl: /{command}\n{HELP}", []


def handle_callback(conn: sqlite3.Connection, data: str) -> str:
    """Verarbeitet Knopfdrücke. Format: 'release_stop' | 'approve:clip:<id>' | 'reject:clip:<id>' | 'cancel:clip:<id>' | 'confirm:perm:<id>'."""
    if data == RELEASE_STOP:
        flags.resume(conn, ACTOR, release_stop=True)
        return "Notbremse gelöst. Posten ist wieder erlaubt."
    try:
        action, kind, raw_id = data.split(":", 2)
        item_id = int(raw_id)
    except ValueError:
        return "Unbekannter Knopf."
    if kind == "clip" and action == "cancel":
        # Automatisch freigegebener Kampagnen-Clip: geplante Posts absagen; zählt als Ablehnung (stoppt die Automatik)
        n = conn.execute("UPDATE posts SET status = 'cancelled', error = 'von Andy gestoppt' "
                         "WHERE clip_id = ? AND status = 'scheduled'", (item_id,)).rowcount
        conn.execute("UPDATE clips SET approved_by = NULL, gate_passed = 0 WHERE id = ?", (item_id,))
        audit(conn, ACTOR, "review.reject", f"clip:{item_id}", "reject", "automatisch freigegeben, gestoppt")
        sent = conn.execute("SELECT COUNT(*) FROM posts WHERE clip_id = ? AND status IN ('posted', 'sending')",
                            (item_id,)).fetchone()[0]
        note = f" {sent} schon gepostet, bitte in der App löschen." if sent else ""
        return (f"Clip #{item_id}: gestoppt, {n} geplante Posts abgesagt.{note} "
                "Kampagnen-Clips laufen wieder über deine Freigabe.")
    if kind == "clip" and action in ("approve", "reject"):
        if conn.execute("SELECT 1 FROM clips WHERE id = ?", (item_id,)).fetchone() is None:
            return f"Clip #{item_id} nicht gefunden."
        if conn.execute("SELECT 1 FROM audit_log WHERE action LIKE 'review.%' AND subject = ?",
                        (f"clip:{item_id}",)).fetchone():
            return f"Clip #{item_id} ist schon entschieden."
        if action == "approve":
            conn.execute("UPDATE clips SET approved_by = ?, gate_passed = 1 WHERE id = ?", (ACTOR, item_id))
            jobs.enqueue(conn, PUBLISH_JOB, {"clip_id": item_id})
        else:
            conn.execute("UPDATE clips SET approved_by = NULL, gate_passed = 0 WHERE id = ?", (item_id,))
        audit(conn, ACTOR, f"review.{action}", f"clip:{item_id}", action)
        if action == "approve":
            note = "" if flags.posting_allowed(conn) else " Posten ist gerade angehalten (/stop oder /pause)."
            return f"Clip #{item_id}: freigegeben, wird nach Plan gepostet.{note}"
        return f"Clip #{item_id}: abgelehnt."
    if kind == "carousel" and action in ("approve", "reject"):
        from clips.carousel.review import decide  # spät: review importiert telegram.keyboard

        return decide(conn, item_id, action)
    if kind == "radar" and action == "build":
        from clips.radar.run import choose  # spät: radar importiert carousel.review → telegram

        return choose(conn, item_id)
    if kind == "camp" and action in ("join", "ignore", "activate", "discard"):
        row = conn.execute("SELECT * FROM campaigns WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            return f"Kampagne #{item_id} nicht gefunden."
        if action == "ignore":
            conn.execute("UPDATE campaigns SET status = 'rejected' WHERE id = ?", (item_id,))
            audit(conn, ACTOR, "campaign.ignore", f"campaign:{item_id}", "rejected")
            return f"Kampagne #{item_id} ignoriert."
        drafts = [r["id"] for r in conn.execute(
            "SELECT id FROM permissions WHERE campaign_id = ? AND confirmed_by_owner_at IS NULL AND revoked_at IS NULL",
            (item_id,))]
        if action == "activate":
            done, errors = [], []
            for pid in drafts:
                try:
                    registry.confirm(conn, pid, actor=ACTOR)
                    done.append(pid)
                except registry.RightsError as exc:
                    errors.append(f"#{pid}: {exc}")
            if not done:
                return f"Kampagne #{item_id}: nichts zu aktivieren. {' '.join(errors)}".strip()
            return f"Kampagne #{item_id} ist aktiv (Erlaubnis {', '.join(f'#{d}' for d in done)}). " + " ".join(errors)
        if action == "discard":
            for pid in drafts:
                registry.revoke(conn, pid, "von Andy verworfen", actor=ACTOR)
            return f"Entwurf für Kampagne #{item_id} verworfen."
        if row["status"] in ("seen", "rejected"):
            conn.execute("UPDATE campaigns SET status = 'joined' WHERE id = ?", (item_id,))
        audit(conn, ACTOR, "campaign.join", f"campaign:{item_id}", "joined")
        jobs.enqueue(conn, "campaigns.extract", {"campaign_id": item_id})
        return f"Kampagne #{item_id} als beigetreten vermerkt. Ich lese jetzt die Regeln von der Kampagnenseite aus …"
    if kind == "sub" and action == "submitted":
        row = conn.execute("SELECT * FROM submissions WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            return f"Einreichung #{item_id} nicht gefunden."
        conn.execute("UPDATE submissions SET status = 'submitted', submitted_at = datetime('now') WHERE id = ?", (item_id,))
        audit(conn, ACTOR, "submission.done", f"submission:{item_id}", "submitted")
        return f"Einreichung #{item_id} als erledigt vermerkt."
    if kind == "out" and action == "contacted":
        conn.execute("UPDATE outreach_candidates SET contacted_at = ? WHERE id = ?", (iso(utcnow()), item_id))
        return "Vermerkt. Kommt eine Zusage: Screenshot mit „zusage twitch:<kanal>“ hier schicken."
    if kind == "perm" and action == "discard":
        try:
            registry.revoke(conn, item_id, "von Andy verworfen", actor=ACTOR)
        except registry.RightsError as exc:
            return f"Erlaubnis #{item_id}: {exc}"
        return f"Erlaubnis #{item_id} verworfen."
    if kind == "perm" and action == "confirm":
        try:
            registry.confirm(conn, item_id, actor=ACTOR)
        except registry.RightsError as exc:
            return f"Erlaubnis #{item_id} nicht bestätigt: {exc}"
        return f"Erlaubnis #{item_id} ist jetzt aktiv."
    return "Unbekannter Knopf."


def handle_text(conn: sqlite3.Connection, text: str) -> tuple[str, int | None]:
    """Freitext: Antwort/Zusatzregeln für die Kampagne, die gerade auf Angaben wartet."""
    cid = campaign_extract.awaiting(conn)
    if cid is None or not text.strip():
        return "Ich verstehe nur Befehle (/help). Antworten auf Kampagnen-Fragen schickst du direkt nach meiner Frage.", None
    campaign_extract.add_extra(conn, cid, text=text.strip())
    jobs.enqueue(conn, "campaigns.extract", {"campaign_id": cid})
    return f"Danke, ich lese Kampagne #{cid} mit deinen Angaben neu ein …", cid


def keyboard(buttons: list[tuple[str, str]]) -> InlineKeyboardMarkup | None:
    if not buttons:
        return None
    return InlineKeyboardMarkup([[InlineKeyboardButton(text, callback_data=data) for text, data in buttons]])


# ---------------------------------------------------------------- Telegram-Anbindung


def build_app(cfg: Config, conn: sqlite3.Connection, token: str, chat_id: int) -> Application:
    app = Application.builder().token(token).build()
    owner = filters.Chat(chat_id=chat_id)
    state: dict = {}

    async def on_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        command = (update.effective_message.text or "").split()[0].lstrip("/").split("@")[0].lower()
        text, buttons = handle_command(conn, cfg, command)
        await update.effective_message.reply_text(text, reply_markup=keyboard(buttons))

    async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        if update.effective_chat is None or update.effective_chat.id != chat_id:
            await query.answer()
            return
        text = handle_callback(conn, query.data or "")
        try:
            await query.answer()
            await query.edit_message_reply_markup(reply_markup=None)
        except TelegramError:
            pass  # z. B. Knopf während eines Neustarts gedrückt: Aktion ist erledigt, nur die Quittung ist zu spät
        await query.message.reply_text(text)

    async def daily_report(context: ContextTypes.DEFAULT_TYPE) -> None:
        await context.bot.send_message(chat_id=chat_id, text=daily_report_text(conn, cfg))

    async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        text, _ = handle_text(conn, update.effective_message.text or "")
        await update.effective_message.reply_text(text)

    async def download(photo, target) -> bool:
        """Telegram-Dateien laden mit Wiederholung (19.11.: Zeitüberschreitung ließ eine Zusage still verschwinden)."""
        for attempt in range(3):
            try:
                file = await photo.get_file(read_timeout=60, connect_timeout=30)
                await file.download_to_drive(target, read_timeout=120, connect_timeout=30)
                return True
            except TelegramError:
                log.warning("telegram_download_failed", extra={"attempt": attempt + 1})
                await asyncio.sleep(3 * (attempt + 1))
        return False

    async def on_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        msg = update.effective_message
        ref = consent.parse_caption(msg.caption)
        if ref:
            target = cfg.data_path / "evidence" / f"consent-{ref[0]}-{ref[1]}-{msg.photo[-1].file_unique_id}.jpg"
            target.parent.mkdir(parents=True, exist_ok=True)
            if not await download(msg.photo[-1], target):
                await msg.reply_text("Telegram hat den Screenshot nicht geliefert (Zeitüberschreitung). "
                                     "Bitte noch einmal mit derselben Bildunterschrift schicken.")
                return
            await msg.reply_text("Zusage erhalten, ich prüfe den Screenshot …")
            if state.get("llm") is None:
                state["llm"] = LLM(conn, cfg)
            pid, text = await asyncio.to_thread(consent.from_screenshot, conn, cfg, state["llm"], ref[0], ref[1],
                                                target, msg.caption)
            buttons = [("Aktivieren", f"confirm:perm:{pid}"), ("Verwerfen", f"discard:perm:{pid}")] if pid else []
            await msg.reply_text(text, reply_markup=keyboard(buttons))
            return
        cid = campaign_extract.awaiting(conn)
        if cid is None:
            await update.effective_message.reply_text(
                "Bild erhalten. Für eine Zusage bitte als Bildunterschrift „zusage twitch:<kanal>“ schreiben.")
            return
        photo = update.effective_message.photo[-1]
        target = cfg.data_path / "evidence" / f"campaign-{cid}-screenshot-{photo.file_unique_id}.jpg"
        target.parent.mkdir(parents=True, exist_ok=True)
        if not await download(photo, target):
            await update.effective_message.reply_text("Telegram hat den Screenshot nicht geliefert. Bitte noch einmal schicken.")
            return
        campaign_extract.add_extra(conn, cid, text=update.effective_message.caption, image=str(target))
        jobs.enqueue(conn, "campaigns.extract", {"campaign_id": cid})
        await update.effective_message.reply_text(f"Danke, ich lese Kampagne #{cid} mit dem Screenshot neu ein …")

    for cmd in ("start", "help", "status", "pause", "resume", "stop", "rights", "auto", "review"):
        app.add_handler(CommandHandler(cmd, on_command, filters=owner))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(owner & filters.TEXT & ~filters.COMMAND, on_text))
    app.add_handler(MessageHandler(owner & filters.PHOTO, on_photo))

    async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
        log.error("telegram_handler_failed", exc_info=context.error)
        if isinstance(update, Update) and update.effective_chat and update.effective_chat.id == chat_id:
            try:
                await context.bot.send_message(chat_id=chat_id, text=f"⚠️ Das hat nicht geklappt ({type(context.error).__name__}). "
                                               "Bitte noch einmal versuchen.")
            except TelegramError:
                pass

    app.add_error_handler(on_error)
    if app.job_queue is not None:
        app.job_queue.run_daily(
            daily_report, time=time(hour=cfg.telegram.daily_report_hour, tzinfo=ZoneInfo(cfg.timezone))
        )
    return app


async def notify(app: Application, chat_id: int, text: str, buttons: list[tuple[str, str]] | None = None) -> None:
    await app.bot.send_message(chat_id=chat_id, text=text, reply_markup=keyboard(buttons or []))


async def notify_html(app: Application, chat_id: int, text: str, buttons: list[tuple[str, str]] | None = None) -> None:
    await app.bot.send_message(chat_id=chat_id, text=text, parse_mode="HTML", reply_markup=keyboard(buttons or []),
                               disable_web_page_preview=True)


def video_meta(cfg: Config, path: Path) -> dict:
    """Maße, Länge und Vorschaubild: Ohne diese Angaben zeigt Telegram Hochkant-Clips als Quadrat."""
    info = tools.probe(cfg, path)
    v = next(st for st in info["streams"] if st.get("codec_type") == "video")
    thumb = path.with_suffix(".thumb.jpg")
    tools.run([tools.ffmpeg(cfg), "-hide_banner", "-loglevel", "error", "-y", "-ss", "1", "-i", str(path),
               "-frames:v", "1", "-vf", "scale=-2:320", "-q:v", "5", str(thumb)])
    return {"width": int(v["width"]), "height": int(v["height"]),
            "duration": round(float(info["format"]["duration"])), "thumbnail": thumb}


async def send_video(app: Application, chat_id: int, path, caption: str, buttons: list[tuple[str, str]],
                     meta: dict | None = None) -> None:
    """Clip-Vorschau (max. 50 MB über die Bot-API)."""
    meta = dict(meta or {})
    thumb = meta.pop("thumbnail", None)
    with open(path, "rb") as fh:
        thumb_fh = open(thumb, "rb") if thumb else None
        try:
            await app.bot.send_video(chat_id=chat_id, video=fh, caption=caption[:1024], supports_streaming=True,
                                     thumbnail=thumb_fh, reply_markup=keyboard(buttons),
                                     read_timeout=120, write_timeout=120, **meta)
        finally:
            if thumb_fh:
                thumb_fh.close()
                Path(thumb).unlink(missing_ok=True)
