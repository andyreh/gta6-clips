"""Telegram-Bot: Befehle, Freigabe-Knöpfe, Tagesbericht.

Der Bot reagiert ausschließlich auf den Chat in TELEGRAM_CHAT_ID; alles andere wird ignoriert.
Die Logik steckt in reinen Funktionen (`handle_command`, `handle_callback`), damit sie testbar ist.
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import time
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, filters

from clips.core import flags
from clips.core.audit import audit
from clips.core.config import Config
from clips.core.status import daily_report_text, rights_text, status_text
from clips.rights import registry

log = logging.getLogger(__name__)

ACTOR = "andy:telegram"
RELEASE_STOP = "release_stop"

HELP = (
    "/status – Zustand\n/pause – Posts anhalten\n/resume – weitermachen\n"
    "/stop – Notbremse (sofort alles anhalten, überlebt Neustarts)\n/rights – Erlaubnisse"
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
    if command == "status":
        return status_text(conn, cfg), []
    if command == "rights":
        return rights_text(conn), []
    if command in ("start", "help"):
        return HELP, []
    return f"Unbekannter Befehl: /{command}\n{HELP}", []


def handle_callback(conn: sqlite3.Connection, data: str) -> str:
    """Verarbeitet Knopfdrücke. Format: 'release_stop' | 'approve:clip:<id>' | 'reject:clip:<id>' | 'confirm:perm:<id>'."""
    if data == RELEASE_STOP:
        flags.resume(conn, ACTOR, release_stop=True)
        return "Notbremse gelöst. Posten ist wieder erlaubt."
    try:
        action, kind, raw_id = data.split(":", 2)
        item_id = int(raw_id)
    except ValueError:
        return "Unbekannter Knopf."
    if kind == "clip" and action in ("approve", "reject"):
        if conn.execute("SELECT 1 FROM clips WHERE id = ?", (item_id,)).fetchone() is None:
            return f"Clip #{item_id} nicht gefunden."
        if action == "approve":
            conn.execute("UPDATE clips SET approved_by = ? WHERE id = ?", (ACTOR, item_id))
        else:
            conn.execute("UPDATE clips SET approved_by = NULL, gate_passed = 0 WHERE id = ?", (item_id,))
        audit(conn, ACTOR, f"review.{action}", f"clip:{item_id}", action)
        return f"Clip #{item_id}: {'freigegeben' if action == 'approve' else 'abgelehnt'}."
    if kind == "camp" and action in ("join", "ignore"):
        row = conn.execute("SELECT * FROM campaigns WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            return f"Kampagne #{item_id} nicht gefunden."
        if action == "ignore":
            conn.execute("UPDATE campaigns SET status = 'rejected' WHERE id = ?", (item_id,))
            audit(conn, ACTOR, "campaign.ignore", f"campaign:{item_id}", "rejected")
            return f"Kampagne #{item_id} ignoriert."
        if row["status"] in ("seen", "rejected"):
            conn.execute("UPDATE campaigns SET status = 'joined' WHERE id = ?", (item_id,))
        audit(conn, ACTOR, "campaign.join", f"campaign:{item_id}", "joined")
        return (
            f"Kampagne #{item_id} als beigetreten vermerkt. Noch nichts wird gepostet.\n"
            f"Jetzt die Regeln aus dem Briefing eintragen (Terminal):\n"
            f"uv run clips campaigns join {item_id}"
        )
    if kind == "perm" and action == "confirm":
        try:
            registry.confirm(conn, item_id, actor=ACTOR)
        except registry.RightsError as exc:
            return f"Erlaubnis #{item_id} nicht bestätigt: {exc}"
        return f"Erlaubnis #{item_id} ist jetzt aktiv."
    return "Unbekannter Knopf."


def keyboard(buttons: list[tuple[str, str]]) -> InlineKeyboardMarkup | None:
    if not buttons:
        return None
    return InlineKeyboardMarkup([[InlineKeyboardButton(text, callback_data=data) for text, data in buttons]])


# ---------------------------------------------------------------- Telegram-Anbindung


def build_app(cfg: Config, conn: sqlite3.Connection, token: str, chat_id: int) -> Application:
    app = Application.builder().token(token).build()
    owner = filters.Chat(chat_id=chat_id)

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
        await query.answer()
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text(text)

    async def daily_report(context: ContextTypes.DEFAULT_TYPE) -> None:
        await context.bot.send_message(chat_id=chat_id, text=daily_report_text(conn, cfg))

    for cmd in ("start", "help", "status", "pause", "resume", "stop", "rights"):
        app.add_handler(CommandHandler(cmd, on_command, filters=owner))
    app.add_handler(CallbackQueryHandler(on_callback))
    if app.job_queue is not None:
        app.job_queue.run_daily(
            daily_report, time=time(hour=cfg.telegram.daily_report_hour, tzinfo=ZoneInfo(cfg.timezone))
        )
    return app


async def notify(app: Application, chat_id: int, text: str, buttons: list[tuple[str, str]] | None = None) -> None:
    await app.bot.send_message(chat_id=chat_id, text=text, reply_markup=keyboard(buttons or []))
