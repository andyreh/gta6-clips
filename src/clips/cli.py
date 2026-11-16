"""Kommandozeile: `uv run clips ...`."""

from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

import typer

from clips.core import flags
from clips.core.config import ROOT, load_config, load_env
from clips.core.db import open_db
from clips.core.logs import setup_logging
from clips.core.status import rights_text, status_text
from clips.rights import registry

app = typer.Typer(no_args_is_help=True, help="GTA-6-Clip-Pipeline")
rights_app = typer.Typer(no_args_is_help=True, help="Rechte-Register (fail-closed)")
app.add_typer(rights_app, name="rights")

ACTOR = "andy:cli"


def _ctx():
    load_env()
    cfg = load_config()
    return cfg, open_db(cfg.db_path)


def _when(value: Optional[str], tz: str) -> Optional[datetime]:
    """'2026-11-19' oder '2026-11-19T06:00' (lokal) oder ISO mit Zeitzone."""
    if not value:
        return None
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.replace(tzinfo=ZoneInfo(tz))


def _csv(value: Optional[str]) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def _fail(exc: Exception) -> None:
    typer.secho(f"Fehler: {exc}", fg="red", err=True)
    raise typer.Exit(1)


# ---------------------------------------------------------------- Betrieb


@app.command()
def run() -> None:
    """Startet Bot und Worker (im Container: Standardbefehl)."""
    load_env()
    setup_logging()
    from clips.app import run as run_app

    asyncio.run(run_app(load_config()))


@app.command()
def migrate() -> None:
    """Legt die Datenbank an bzw. bringt sie auf den neuesten Stand."""
    cfg, conn = _ctx()
    typer.echo(f"Datenbank: {cfg.db_path}")


@app.command()
def status() -> None:
    cfg, conn = _ctx()
    typer.echo(status_text(conn, cfg))


@app.command()
def stop() -> None:
    """Notbremse: hält sofort alle Posts an (persistent)."""
    _, conn = _ctx()
    flags.emergency_stop(conn, ACTOR)
    typer.secho("NOTBREMSE AKTIV", fg="red")


@app.command()
def pause() -> None:
    _, conn = _ctx()
    flags.pause(conn, ACTOR)
    typer.echo("Pausiert.")


@app.command()
def resume(release_stop: bool = typer.Option(False, "--release-stop", help="auch die Notbremse lösen")) -> None:
    _, conn = _ctx()
    if flags.is_set(conn, flags.STOP) and not release_stop:
        _fail(RuntimeError("Notbremse aktiv – mit --release-stop ausdrücklich lösen"))
    ok = flags.resume(conn, ACTOR, release_stop=release_stop)
    typer.echo("Posten erlaubt." if ok else "Posten weiterhin gesperrt.")


# ---------------------------------------------------------------- Rechte


@rights_app.command("add-streamer")
def add_streamer(
    platform: str = typer.Argument(..., help="twitch | kick | youtube"),
    login: str = typer.Argument(...),
    name: Optional[str] = typer.Option(None, help="Anzeigename"),
    language: Optional[str] = typer.Option(None, help="de | en"),
    status: str = typer.Option("unknown", help="unknown | watch | blocked"),
    credit: Optional[str] = typer.Option(None, help="Credit-Handle, z. B. @name"),
) -> None:
    _, conn = _ctx()
    try:
        sid = registry.add_streamer(conn, platform, login, name, language, status, credit, actor=ACTOR)
    except Exception as exc:
        _fail(exc)
    typer.echo(f"Streamer #{sid} angelegt.")


@rights_app.command("add-permission")
def add_permission(
    streamer: str = typer.Argument(..., help="ID oder plattform:login"),
    kind: str = typer.Option(..., help="campaign | direct_written | direct_oauth | public_statement"),
    targets: str = typer.Option(..., help="z. B. tiktok,youtube,instagram"),
    languages: str = typer.Option(..., help="z. B. de oder de,en"),
    ingest: str = typer.Option("official", help="official | recorder | local_file (kommagetrennt)"),
    evidence: Optional[Path] = typer.Option(None, help="Nachweisdatei (Screenshot/PDF)"),
    evidence_url: Optional[str] = typer.Option(None, help="Nachweis-Link"),
    campaign_id: Optional[int] = typer.Option(None),
    valid_from: Optional[str] = typer.Option(None, help="Standard: jetzt"),
    valid_until: Optional[str] = typer.Option(None),
    footage_from: Optional[str] = typer.Option(None),
    footage_until: Optional[str] = typer.Option(None),
    credit_text: Optional[str] = typer.Option(None),
    hashtags: Optional[str] = typer.Option(None, help="Pflicht-Hashtags, kommagetrennt"),
    description: Optional[str] = typer.Option(None, help="Pflichttext Beschreibung"),
    disclosure: Optional[bool] = typer.Option(None, "--disclosure/--no-disclosure", help="Werbekennzeichnung"),
    forbidden: Optional[str] = typer.Option(None, help="z. B. negative_portrayal,logos"),
    translation: bool = typer.Option(False, help="Übersetzung erlaubt"),
    compilation: bool = typer.Option(False, help="Zusammenschnitte erlaubt"),
    notes: Optional[str] = typer.Option(None),
) -> None:
    """Legt eine Erlaubnis als ENTWURF an. Aktiv erst nach `rights confirm`."""
    cfg, conn = _ctx()
    try:
        s = registry.find_streamer(conn, streamer)
        path = registry.store_evidence(evidence, cfg.data_path / "evidence") if evidence else None
        pid = registry.add_permission(
            conn, s["id"], kind, _csv(targets), _csv(languages), _csv(ingest),
            evidence_path=path, evidence_url=evidence_url, campaign_id=campaign_id,
            valid_from=_when(valid_from, cfg.timezone), valid_until=_when(valid_until, cfg.timezone),
            footage_from=_when(footage_from, cfg.timezone), footage_until=_when(footage_until, cfg.timezone),
            credit_text=credit_text, required_hashtags=_csv(hashtags), required_description=description,
            disclosure_required=disclosure, forbidden=_csv(forbidden),
            translation_allowed=translation, compilation_allowed=compilation, notes=notes, actor=ACTOR,
        )
    except Exception as exc:
        _fail(exc)
    typer.echo(f"Erlaubnis #{pid} als Entwurf angelegt. Aktivieren: uv run clips rights confirm {pid}")


@rights_app.command()
def confirm(permission_id: int, yes: bool = typer.Option(False, "--yes", help="ohne Rückfrage")) -> None:
    """Aktiviert eine Erlaubnis (nur Andy)."""
    _, conn = _ctx()
    try:
        p = registry.get_permission(conn, permission_id)
        s = registry.find_streamer(conn, str(p["streamer_id"]))
    except Exception as exc:
        _fail(exc)
    typer.echo(
        f"#{p['id']} {s['platform']}:{s['login']} · {p['kind']} · Ziele {p['target_platforms']} · "
        f"Sprachen {p['languages']} · Ingest {p['ingest_modes']} · gültig ab {p['valid_from']} "
        f"bis {p['valid_until'] or 'offen'} · Nachweis {p['evidence_path'] or p['evidence_url']}"
    )
    if not yes and not typer.confirm("Diese Erlaubnis aktivieren?"):
        raise typer.Exit(1)
    try:
        registry.confirm(conn, permission_id, actor=ACTOR)
    except Exception as exc:
        _fail(exc)
    typer.secho(f"Erlaubnis #{permission_id} ist aktiv.", fg="green")


@rights_app.command()
def revoke(permission_id: int, reason: str = typer.Option(..., help="Grund")) -> None:
    _, conn = _ctx()
    try:
        registry.revoke(conn, permission_id, reason, actor=ACTOR)
    except Exception as exc:
        _fail(exc)
    typer.echo(f"Erlaubnis #{permission_id} widerrufen.")


@rights_app.command()
def block(streamer: str, reason: str = typer.Option(..., help="Grund")) -> None:
    """Harte Sperre: Sperrliste + alle Erlaubnisse widerrufen."""
    _, conn = _ctx()
    try:
        s = registry.find_streamer(conn, streamer)
        registry.block_streamer(conn, s["id"], reason, actor=ACTOR)
    except Exception as exc:
        _fail(exc)
    typer.echo(f"{s['platform']}:{s['login']} gesperrt.")


@rights_app.command("list")
def list_cmd(streamers: bool = typer.Option(False, "--streamers", help="Streamer statt Erlaubnisse")) -> None:
    _, conn = _ctx()
    if streamers:
        for s in registry.list_streamers(conn):
            typer.echo(f"#{s['id']:>3} {s['status']:<8} {s['platform']}:{s['login']}  {s['notes'] or ''}")
    else:
        typer.echo(rights_text(conn, limit=1000))


@rights_app.command("import")
def import_cmd(path: Path = typer.Argument(ROOT / "config" / "seed.yaml")) -> None:
    _, conn = _ctx()
    try:
        result = registry.import_seed(conn, path, actor=ACTOR)
    except Exception as exc:
        _fail(exc)
    typer.echo(f"Neu: {result['added']}, schon vorhanden: {result['skipped']}, Sperrliste: {result['blocklist']}")


if __name__ == "__main__":
    app()
