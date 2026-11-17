"""Zusage eines Streamers per Screenshot eintragen (Telegram: Foto mit Bildunterschrift „zusage twitch:<name>“).

Claude prüft, ob der Screenshot eine klare Zustimmung zeigt, und liest Einschränkungen aus.
Daraus entsteht ein Erlaubnis-Entwurf (direct_written, Nachweis = Screenshot); aktiv erst nach Andys Knopfdruck.
"""

from __future__ import annotations

import base64
import re
import sqlite3
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from clips.core.config import ROOT, Config
from clips.editor.llm import LLM
from clips.rights import registry

CAPTION = re.compile(r"^\s*/?zusage\s+(twitch|kick|youtube):([A-Za-z0-9_\-.]+)", re.I)


class Consent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    zustimmung: bool
    absender: str | None = None
    plattformen: list[Literal["tiktok", "youtube", "instagram"]] = Field(default_factory=list)
    uebersetzung_erlaubt: bool = False
    zusammenschnitte_erlaubt: bool = False
    einschraenkungen: str | None = None
    editor_eingetragen: bool | None = None
    begruendung: str = Field(max_length=300)


_NS = {"anyOf": [{"type": "string"}, {"type": "null"}]}
CONSENT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["zustimmung", "absender", "plattformen", "uebersetzung_erlaubt", "zusammenschnitte_erlaubt",
                 "einschraenkungen", "editor_eingetragen", "begruendung"],
    "properties": {
        "zustimmung": {"type": "boolean"}, "absender": _NS,
        "plattformen": {"type": "array", "items": {"type": "string", "enum": ["tiktok", "youtube", "instagram"]}},
        "uebersetzung_erlaubt": {"type": "boolean"}, "zusammenschnitte_erlaubt": {"type": "boolean"},
        "einschraenkungen": _NS, "editor_eingetragen": {"anyOf": [{"type": "boolean"}, {"type": "null"}]},
        "begruendung": {"type": "string"},
    },
}


def parse_caption(caption: str | None) -> tuple[str, str] | None:
    m = CAPTION.match(caption or "")
    return (m.group(1).lower(), m.group(2).lower()) if m else None


def from_screenshot(conn: sqlite3.Connection, cfg: Config, llm: LLM, platform: str, login: str, image: Path,
                    caption: str | None = None) -> tuple[int | None, str]:
    """Gibt (Entwurf-ID oder None, Antworttext für Andy) zurück."""
    data = base64.standard_b64encode(image.read_bytes()).decode()
    result = llm.structured(
        model=cfg.editor.chief_model, purpose="consent", system=(ROOT / "prompts" / "consent.md").read_text(encoding="utf-8"),
        schema=CONSENT_SCHEMA, out=Consent, effort="low", max_tokens=1500,
        content=[{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}},
                 {"type": "text", "text": f"Angefragter Kanal: {platform}:{login}. Bildunterschrift von Andy: {caption or ''}"}],
    )
    if result is None:
        return None, "Den Screenshot konnte ich nicht auswerten. Bitte noch einmal schicken."
    if not result.zustimmung:
        return None, f"Keine klare Zustimmung erkannt: {result.begruendung} Nichts angelegt."
    try:
        s = registry.find_streamer(conn, f"{platform}:{login}")
        sid = s["id"]
    except registry.RightsError:
        sid = registry.add_streamer(conn, platform, login, result.absender or login, language="de", status="watch",
                                    actor="andy:telegram")
    streamer = conn.execute("SELECT * FROM streamers WHERE id = ?", (sid,)).fetchone()
    modes = {"twitch": ["official", "recorder"], "kick": ["recorder"], "youtube": ["local_file"]}[platform]
    targets = result.plattformen or ["tiktok", "youtube", "instagram"]
    pid = registry.add_permission(
        conn, sid, "direct_written", targets, [streamer["language"] or "de"], modes,
        evidence_path=registry.store_evidence(image, cfg.data_path / "evidence"),
        translation_allowed=result.uebersetzung_erlaubt, compilation_allowed=result.zusammenschnitte_erlaubt,
        notes=" | ".join(filter(None, ["per Telegram-Screenshot", result.einschraenkungen,
                                       {True: "Editor eingetragen", False: "Editor abgelehnt"}.get(result.editor_eingetragen)])),
        actor="andy:telegram",
    )
    lines = [f"Zusage von {streamer['display_name']} ({platform}) erkannt: {result.begruendung}",
             f"Plattformen: {', '.join(targets)} · Sprache: {streamer['language'] or 'de'} · Mitschnitt: "
             f"{'ja' if 'recorder' in modes else 'nein'}",
             f"Übersetzung: {'ja' if result.uebersetzung_erlaubt else 'nein'} · Zusammenschnitte: "
             f"{'ja' if result.zusammenschnitte_erlaubt else 'nein'}"]
    if result.einschraenkungen:
        lines.append(f"Einschränkung: {result.einschraenkungen} (bitte selbst im Blick behalten)")
    lines.append(f"Erlaubnis #{pid} ist ein Entwurf.")
    return pid, "\n".join(lines)
