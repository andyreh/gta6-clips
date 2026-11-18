"""Rechte-Register (R1): fail-closed. Standard ist „verboten“.

`check()` ist die zentrale Funktion, die jede Stufe (Ingest, Render, Post) befragt.
Neue Erlaubnisse sind inaktiv, bis Andy sie bestätigt (`confirmed_by_owner_at`).
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from clips.core.audit import audit
from clips.core.db import iso, parse_iso, utcnow
from clips.rights.rules import (
    INGEST_MODES,
    KIND_PRIORITY,
    KINDS,
    LANGUAGES,
    SOURCE_PLATFORMS,
    TARGET_PLATFORMS,
    Decision,
    Rules,
    json_list,
)


class RightsError(ValueError):
    pass


# D2 (Andy, 16./17.11.): Mitschnitt bei Kampagnen und bei ausdrücklicher Zusage des Streamers.
# 18.11. (Andy, Regel-Vorschlag Punkt 1): eine öffentliche Clip-Erlaubnis („Clips erlaubt“) zählt wie eine Zusage,
# sobald Andy den Fund bestätigt hat.
RECORDER_KINDS = ("campaign", "direct_written", "direct_oauth", "public_statement")


# ---------------------------------------------------------------- Prüfung


def check(
    conn: sqlite3.Connection,
    streamer_id: int,
    source_platform: str,
    target_platform: str,
    language: str,
    recorded_at: datetime,
    ingest_mode: str,
    *,
    allow_recorder: bool = False,
    now: datetime | None = None,
    actor: str = "system",
    log: bool = True,
) -> Decision:
    """Erlaubt nur, wenn eine bestätigte, gültige Erlaubnis jede Bedingung abdeckt.

    `allow_recorder` ist der globale Schalter `ingest.allow_recorder` (D2) und muss vom
    Aufrufer aus der Konfiguration durchgereicht werden; Standard ist aus.
    """
    try:
        decision = _check(
            conn, streamer_id, source_platform, target_platform, language,
            recorded_at, ingest_mode, allow_recorder, now or utcnow(),
        )
    except Exception as exc:  # fail-closed: jeder Fehler ist ein Verbot
        decision = Decision(allowed=False, reason=f"Fehler bei der Prüfung: {type(exc).__name__}: {exc}")
    if log:
        try:
            audit(
                conn, actor, "rights.check", f"streamer:{streamer_id}",
                "allow" if decision.allowed else "deny", decision.reason,
                {
                    "source": source_platform, "target": target_platform, "language": language,
                    "recorded_at": str(recorded_at), "ingest_mode": ingest_mode,
                    "permission_id": decision.permission_id,
                },
            )
        except Exception:
            pass
    return decision


def _deny(reason: str) -> Decision:
    return Decision(allowed=False, reason=reason)


def _check(
    conn: sqlite3.Connection,
    streamer_id: int,
    source_platform: str,
    target_platform: str,
    language: str,
    recorded_at: datetime,
    ingest_mode: str,
    allow_recorder: bool,
    now: datetime,
) -> Decision:
    if recorded_at.tzinfo is None:
        return _deny("Aufnahmezeitpunkt ohne Zeitzone")
    if now.tzinfo is None:
        return _deny("Prüfzeitpunkt ohne Zeitzone")
    if source_platform not in SOURCE_PLATFORMS:
        return _deny(f"unbekannte Quellplattform: {source_platform}")
    if target_platform not in TARGET_PLATFORMS:
        return _deny(f"unbekannte Zielplattform: {target_platform}")
    if language not in LANGUAGES:
        return _deny(f"unbekannte Sprache: {language}")
    if ingest_mode not in INGEST_MODES:
        return _deny(f"unbekannter Ingest-Modus: {ingest_mode}")
    if ingest_mode == "recorder" and not allow_recorder:
        return _deny("Mitschnitt (recorder) ist global ausgeschaltet (ingest.allow_recorder = false)")
    if source_platform == "youtube" and ingest_mode != "local_file":
        return _deny("YouTube-Streams werden nicht heruntergeladen (R5)")

    streamer = conn.execute("SELECT * FROM streamers WHERE id = ?", (streamer_id,)).fetchone()
    if streamer is None:
        return _deny("Streamer nicht im Register")
    if streamer["platform"] != source_platform:
        return _deny("Quellplattform passt nicht zum Streamer")
    if streamer["status"] == "blocked":
        return _deny("Streamer ist gesperrt (Status blocked)")
    if _on_blocklist(conn, streamer):
        return _deny("Streamer steht auf der Sperrliste")

    rows = conn.execute(
        "SELECT p.*, c.status AS campaign_status FROM permissions p "
        "LEFT JOIN campaigns c ON c.id = p.campaign_id WHERE p.streamer_id = ?",
        (streamer_id,),
    ).fetchall()
    if not rows:
        return _deny("keine Erlaubnis für diesen Streamer")

    reasons: list[str] = []
    matches = []
    for p in rows:
        why = _permission_mismatch(p, target_platform, language, recorded_at, ingest_mode, now)
        if why:
            reasons.append(f"#{p['id']}: {why}")
        else:
            matches.append(p)
    if not matches:
        return _deny("keine passende Erlaubnis (" + "; ".join(reasons) + ")")

    best = sorted(matches, key=lambda p: (KIND_PRIORITY[p["kind"]], p["id"]))[0]
    return Decision(
        allowed=True,
        permission_id=best["id"],
        rules=_rules(best),
        reason=f"Erlaubnis #{best['id']} ({best['kind']})",
    )


def _permission_mismatch(
    p: sqlite3.Row, target: str, language: str, recorded_at: datetime, ingest_mode: str, now: datetime
) -> str | None:
    if p["confirmed_by_owner_at"] is None:
        return "nicht von Andy bestätigt"
    if p["revoked_at"] is not None:
        return "widerrufen"
    if not (p["evidence_path"] or p["evidence_url"]):
        return "kein Nachweis"
    if p["kind"] not in KINDS:
        return "unbekannte Art"
    if now < parse_iso(p["valid_from"]):
        return "noch nicht gültig"
    if p["valid_until"] and now >= parse_iso(p["valid_until"]):
        return "abgelaufen"
    if p["footage_from"] and recorded_at < parse_iso(p["footage_from"]):
        return "Aufnahme vor dem erlaubten Fenster"
    if p["footage_until"] and recorded_at >= parse_iso(p["footage_until"]):
        return "Aufnahme nach dem erlaubten Fenster"
    if target not in json_list(p["target_platforms"]):
        return f"Zielplattform {target} nicht erlaubt"
    if language not in json_list(p["languages"]):
        return f"Sprache {language} nicht erlaubt"
    if ingest_mode not in json_list(p["ingest_modes"]):
        return f"Ingest-Modus {ingest_mode} nicht erlaubt"
    if ingest_mode == "recorder" and p["kind"] not in RECORDER_KINDS:
        return "Mitschnitt nur bei Kampagne oder ausdrücklicher Zusage des Streamers (D2)"
    if p["kind"] == "campaign":
        if p["campaign_id"] is None:
            return "Kampagnen-Erlaubnis ohne Kampagne"
        if p["campaign_status"] != "active":
            return f"Kampagne nicht aktiv ({p['campaign_status']})"
        if not p["disclosure_required"]:
            return "bezahlte Kampagne ohne Kennzeichnungspflicht (R3)"
    return None


def _rules(p: sqlite3.Row) -> Rules:
    return Rules(
        credit_required=bool(p["credit_required"]),
        credit_text=p["credit_text"],
        required_hashtags=json_list(p["required_hashtags"]),
        required_description=p["required_description"],
        disclosure_required=bool(p["disclosure_required"]),
        forbidden=json_list(p["forbidden"]),
        translation_allowed=bool(p["translation_allowed"]),
        compilation_allowed=bool(p["compilation_allowed"]),
        campaign_id=p["campaign_id"],
        kind=p["kind"],
    )


def _on_blocklist(conn: sqlite3.Connection, streamer: sqlite3.Row) -> bool:
    keys = [f"{streamer['platform']}:{streamer['login'].lower()}"]
    if streamer["platform_user_id"]:
        keys.append(f"{streamer['platform']}:id:{streamer['platform_user_id']}")
    q = "SELECT 1 FROM blocklist WHERE kind = 'streamer' AND lower(value) IN (%s)" % ",".join("?" * len(keys))
    return conn.execute(q, keys).fetchone() is not None


# ---------------------------------------------------------------- Pflege


def find_streamer(conn: sqlite3.Connection, ref: str) -> sqlite3.Row:
    """`ref` ist eine ID oder `plattform:login`."""
    if ref.isdigit():
        row = conn.execute("SELECT * FROM streamers WHERE id = ?", (int(ref),)).fetchone()
    elif ":" in ref:
        platform, login = ref.split(":", 1)
        row = conn.execute(
            "SELECT * FROM streamers WHERE platform = ? AND lower(login) = lower(?)", (platform, login)
        ).fetchone()
    else:
        raise RightsError("Streamer als ID oder plattform:login angeben")
    if row is None:
        raise RightsError(f"Streamer nicht gefunden: {ref}")
    return row


def add_streamer(
    conn: sqlite3.Connection,
    platform: str,
    login: str,
    display_name: str | None = None,
    language: str | None = None,
    status: str = "unknown",
    credit_handle: str | None = None,
    platform_user_id: str | None = None,
    notes: str | None = None,
    actor: str = "andy",
) -> int:
    if platform not in SOURCE_PLATFORMS:
        raise RightsError(f"unbekannte Plattform: {platform}")
    if status == "allowed":
        raise RightsError("Status 'allowed' entsteht nur durch eine bestätigte Erlaubnis")
    login = login.strip().lower()
    cur = conn.execute(
        "INSERT INTO streamers (display_name, platform, platform_user_id, login, language, credit_handle, "
        "status, notes) VALUES (?,?,?,?,?,?,?,?)",
        (display_name or login, platform, platform_user_id, login, language,
         credit_handle or f"@{login}", status, notes),
    )
    audit(conn, actor, "rights.add_streamer", f"{platform}:{login}", status)
    return cur.lastrowid


def _list(values: list[str] | tuple[str, ...] | None, allowed: tuple[str, ...], what: str) -> str:
    vals = [v.strip().lower() for v in (values or []) if v.strip()]
    if not vals:
        raise RightsError(f"{what}: mindestens ein Wert nötig")
    bad = [v for v in vals if v not in allowed]
    if bad:
        raise RightsError(f"{what}: unbekannt {bad}, erlaubt {list(allowed)}")
    return json.dumps(sorted(set(vals)))


def store_evidence(evidence_file: Path, evidence_dir: Path) -> str:
    """Kopiert den Nachweis unveränderlich (Name = SHA-256) nach data/evidence/."""
    if not evidence_file.is_file():
        raise RightsError(f"Nachweisdatei fehlt: {evidence_file}")
    digest = hashlib.sha256(evidence_file.read_bytes()).hexdigest()
    evidence_dir.mkdir(parents=True, exist_ok=True)
    target = evidence_dir / f"{digest}{evidence_file.suffix.lower()}"
    if not target.exists():
        shutil.copy2(evidence_file, target)
    return str(target)


def add_permission(
    conn: sqlite3.Connection,
    streamer_id: int,
    kind: str,
    target_platforms: list[str],
    languages: list[str],
    ingest_modes: list[str],
    *,
    evidence_path: str | None = None,
    evidence_url: str | None = None,
    campaign_id: int | None = None,
    valid_from: datetime | None = None,
    valid_until: datetime | None = None,
    footage_from: datetime | None = None,
    footage_until: datetime | None = None,
    credit_required: bool = True,
    credit_text: str | None = None,
    required_hashtags: list[str] | None = None,
    required_description: str | None = None,
    disclosure_required: bool | None = None,
    forbidden: list[str] | None = None,
    translation_allowed: bool = False,
    compilation_allowed: bool = False,
    oauth_token_ref: str | None = None,
    notes: str | None = None,
    actor: str = "andy",
) -> int:
    """Legt eine Erlaubnis als Entwurf an. Aktiv wird sie erst durch `confirm()`."""
    if kind not in KINDS:
        raise RightsError(f"unbekannte Art: {kind}")
    if not (evidence_path or evidence_url):
        raise RightsError("Nachweis ist Pflicht (Datei oder URL)")
    if kind == "campaign":
        if campaign_id is None:
            raise RightsError("Kampagnen-Erlaubnis braucht eine Kampagne")
        if disclosure_required is False:
            raise RightsError("Bezahlte Kampagnen-Clips müssen gekennzeichnet werden (R3)")
        disclosure_required = True
    if kind == "direct_oauth" and not oauth_token_ref:
        raise RightsError("direct_oauth braucht einen Token-Verweis")
    if conn.execute("SELECT 1 FROM streamers WHERE id = ?", (streamer_id,)).fetchone() is None:
        raise RightsError("Streamer nicht im Register")
    for a, b, what in ((valid_from, valid_until, "Gültigkeit"), (footage_from, footage_until, "Aufnahmefenster")):
        if a and b and b <= a:
            raise RightsError(f"{what}: Ende liegt vor dem Anfang")

    cur = conn.execute(
        "INSERT INTO permissions (streamer_id, kind, campaign_id, evidence_path, evidence_url, footage_from, "
        "footage_until, valid_from, valid_until, target_platforms, languages, ingest_modes, credit_required, "
        "credit_text, required_hashtags, required_description, disclosure_required, forbidden, "
        "translation_allowed, compilation_allowed, oauth_token_ref, notes) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            streamer_id, kind, campaign_id, evidence_path, evidence_url,
            iso(footage_from) if footage_from else None,
            iso(footage_until) if footage_until else None,
            iso(valid_from or utcnow()),
            iso(valid_until) if valid_until else None,
            _list(target_platforms, TARGET_PLATFORMS, "Zielplattformen"),
            _list(languages, LANGUAGES, "Sprachen"),
            _list(ingest_modes, INGEST_MODES, "Ingest-Modi"),
            int(credit_required), credit_text,
            json.dumps(required_hashtags or []), required_description,
            int(bool(disclosure_required)),
            json.dumps(forbidden or []),
            int(translation_allowed), int(compilation_allowed), oauth_token_ref, notes,
        ),
    )
    audit(conn, actor, "rights.add_permission", f"permission:{cur.lastrowid}", "draft",
          details={"streamer_id": streamer_id, "kind": kind})
    return cur.lastrowid


def get_permission(conn: sqlite3.Connection, permission_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM permissions WHERE id = ?", (permission_id,)).fetchone()
    if row is None:
        raise RightsError(f"Erlaubnis #{permission_id} nicht gefunden")
    return row


def confirm(conn: sqlite3.Connection, permission_id: int, actor: str = "andy") -> None:
    """Aktiviert eine Erlaubnis. Nur Andy ruft das auf (CLI oder Telegram-Knopf)."""
    p = get_permission(conn, permission_id)
    if p["revoked_at"]:
        raise RightsError("widerrufene Erlaubnis kann nicht bestätigt werden")
    if p["confirmed_by_owner_at"]:
        raise RightsError("bereits bestätigt")
    streamer = conn.execute("SELECT * FROM streamers WHERE id = ?", (p["streamer_id"],)).fetchone()
    if _on_blocklist(conn, streamer):
        raise RightsError("Streamer steht auf der Sperrliste – erst dort entfernen")
    if p["kind"] == "campaign":
        camp = conn.execute("SELECT status FROM campaigns WHERE id = ?", (p["campaign_id"],)).fetchone()
        if camp is None or camp["status"] in ("exhausted", "ended", "rejected"):
            raise RightsError(f"Kampagne nicht nutzbar ({camp['status'] if camp else 'fehlt'})")
    conn.execute("BEGIN")
    try:
        conn.execute("UPDATE permissions SET confirmed_by_owner_at = ? WHERE id = ?", (iso(utcnow()), permission_id))
        conn.execute("UPDATE streamers SET status = 'allowed' WHERE id = ?", (p["streamer_id"],))
        if p["kind"] == "campaign":
            # Bestätigen heißt: Andy ist beigetreten und hat die Regeln eingetragen → Kampagne aktiv
            conn.execute("UPDATE campaigns SET status = 'active' WHERE id = ?", (p["campaign_id"],))
        audit(conn, actor, "rights.confirm", f"permission:{permission_id}", "active")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def revoke(conn: sqlite3.Connection, permission_id: int, reason: str, actor: str = "andy") -> None:
    get_permission(conn, permission_id)
    conn.execute(
        "UPDATE permissions SET revoked_at = ?, notes = COALESCE(notes || ' | ', '') || ? WHERE id = ?",
        (iso(utcnow()), f"widerrufen: {reason}", permission_id),
    )
    audit(conn, actor, "rights.revoke", f"permission:{permission_id}", "revoked", reason)


def block_streamer(conn: sqlite3.Connection, streamer_id: int, reason: str, actor: str = "andy") -> None:
    """Harte Sperre (z. B. nach Löschaufforderung): Sperrliste + alle Erlaubnisse widerrufen."""
    s = conn.execute("SELECT * FROM streamers WHERE id = ?", (streamer_id,)).fetchone()
    if s is None:
        raise RightsError("Streamer nicht im Register")
    conn.execute(
        "INSERT OR IGNORE INTO blocklist (kind, value, reason, created_at) VALUES ('streamer', ?, ?, ?)",
        (f"{s['platform']}:{s['login'].lower()}", reason, iso(utcnow())),
    )
    conn.execute("UPDATE streamers SET status = 'blocked' WHERE id = ?", (streamer_id,))
    for p in conn.execute(
        "SELECT id FROM permissions WHERE streamer_id = ? AND revoked_at IS NULL", (streamer_id,)
    ).fetchall():
        revoke(conn, p["id"], f"Sperre: {reason}", actor)
    audit(conn, actor, "rights.block", f"streamer:{streamer_id}", "blocked", reason)


def list_permissions(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT p.*, s.platform, s.login, s.status AS streamer_status FROM permissions p "
        "JOIN streamers s ON s.id = p.streamer_id ORDER BY p.id"
    ).fetchall()


def list_streamers(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM streamers ORDER BY status, platform, login").fetchall()


def permission_state(p: sqlite3.Row, now: datetime | None = None) -> str:
    now = now or utcnow()
    if p["revoked_at"]:
        return "widerrufen"
    if not p["confirmed_by_owner_at"]:
        return "Entwurf"
    if p["valid_until"] and now >= parse_iso(p["valid_until"]):
        return "abgelaufen"
    return "aktiv"


# ---------------------------------------------------------------- Seed


def import_seed(conn: sqlite3.Connection, path: Path, actor: str = "seed") -> dict[str, int]:
    """Importiert Streamer (nur watch/blocked/unknown) und Sperrlisten-Einträge.

    Ein Seed legt nie Erlaubnisse an – aktiv wird nur, was Andy einzeln bestätigt.
    """
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if data.get("permissions"):
        raise RightsError("Seed-Dateien dürfen keine Erlaubnisse enthalten")
    added = skipped = 0
    for s in data.get("streamers", []):
        status = s.get("status", "unknown")
        if status not in ("watch", "blocked", "unknown"):
            raise RightsError(f"Seed-Status nicht erlaubt: {status} ({s.get('login')})")
        exists = conn.execute(
            "SELECT 1 FROM streamers WHERE platform = ? AND lower(login) = lower(?)", (s["platform"], s["login"])
        ).fetchone()
        if exists:
            skipped += 1
            continue
        add_streamer(
            conn, s["platform"], s["login"], s.get("display_name"), s.get("language"), status,
            s.get("credit_handle"), notes=s.get("notes"), actor=actor,
        )
        added += 1
    blocked = 0
    for b in data.get("blocklist", []):
        cur = conn.execute(
            "INSERT OR IGNORE INTO blocklist (kind, value, reason, created_at) VALUES (?, ?, ?, ?)",
            (b.get("kind", "streamer"), b["value"].lower(), b.get("reason", ""), iso(utcnow())),
        )
        blocked += cur.rowcount
    audit(conn, actor, "rights.import_seed", str(path), "ok",
          details={"added": added, "skipped": skipped, "blocklist": blocked})
    return {"added": added, "skipped": skipped, "blocklist": blocked}
