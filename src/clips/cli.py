"""Kommandozeile: `./clips ...`."""

from __future__ import annotations

import asyncio
import os
from datetime import datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

import typer

from clips.core import flags, jobs
from clips.core.config import ROOT, load_config, load_env
from clips.core.db import open_db
from clips.core.logs import setup_logging
from clips.core.status import rights_text, status_text
from clips.rights import registry

app = typer.Typer(no_args_is_help=True, help="GTA-6-Clip-Pipeline")
rights_app = typer.Typer(no_args_is_help=True, help="Rechte-Register (fail-closed)")
campaigns_app = typer.Typer(no_args_is_help=True, help="Kampagnen-Monitor")
app.add_typer(rights_app, name="rights")
app.add_typer(campaigns_app, name="campaigns")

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
    ice = Path(__file__).resolve().parents[2] / "AUF_EIS"
    if ice.exists():  # Projekt ruht (Andy, 01.12.): kein Start, keine API-Kosten. Reaktivieren: Datei löschen
        typer.echo(f"Projekt liegt auf Eis – Start verweigert. Zum Reaktivieren {ice} löschen.", err=True)
        raise typer.Exit(1)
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
    typer.echo(f"Erlaubnis #{pid} als Entwurf angelegt. Aktivieren: ./clips rights confirm {pid}")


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


# ---------------------------------------------------------------- Kampagnen


@campaigns_app.command("list")
def campaigns_list(all_: bool = typer.Option(False, "--all", help="auch Kampagnen ohne Treffer")) -> None:
    _, conn = _ctx()
    q = "SELECT * FROM campaigns" + ("" if all_ else " WHERE match_reason IS NOT NULL") + " ORDER BY id"
    for c in conn.execute(q):
        rate = f"{c['rate_per_1k_usd']:.2f}$/1k" if c["rate_per_1k_usd"] is not None else "-"
        typer.echo(f"#{c['id']:>3} {c['status']:<9} {c['source']:<15} {rate:<9} {c['title'][:50]}  [{c['match_reason'] or ''}]")


@campaigns_app.command("poll")
def campaigns_poll() -> None:
    """Einmal alle Quellen prüfen; Meldungen erscheinen hier statt in Telegram."""
    from clips.campaigns import monitor

    _, conn = _ctx()

    async def show(text: str, buttons: list[tuple[str, str]]) -> None:
        typer.echo("---\n" + text)

    stats = asyncio.run(monitor.poll(conn, show))
    typer.echo(f"=== gesehen {stats['seen']}, neu {stats['new']}, Meldungen {stats['alerts']}")


@campaigns_app.command("join")
def campaigns_join(campaign_id: int) -> None:
    """Nach dem Beitritt: Regeln automatisch von der Kampagnenseite lesen, nur bei Lücken nachfragen, dann aktivieren."""
    from clips.campaigns import extract
    from clips.editor.llm import LLM

    cfg, conn = _ctx()
    if conn.execute("SELECT 1 FROM campaigns WHERE id = ?", (campaign_id,)).fetchone() is None:
        _fail(RuntimeError(f"Kampagne #{campaign_id} nicht gefunden"))
    llm = LLM(conn, cfg)
    for round_ in (1, 2):
        typer.echo("Lese die Kampagnenseite aus …")
        rules, det = extract.read_rules(conn, cfg, llm, campaign_id)
        if rules is None:
            _fail(RuntimeError("Regeln konnten nicht gelesen werden"))
        drafts, questions = extract.apply(conn, cfg, campaign_id, rules, det)
        typer.echo("\n" + extract.summary(conn, campaign_id, rules, det, drafts, []) + "\n")
        if not questions or round_ == 2:
            break
        answers = []
        for q in questions:
            a = typer.prompt(q, default="", show_default=False)
            if a.strip():
                answers.append(f"Frage: {q}\nAntwort von Andy: {a.strip()}")
        if not answers:
            break
        extract.add_extra(conn, campaign_id, text="\n\n".join(answers))
    if not drafts:
        _fail(RuntimeError("Kein Streamer zuordenbar – nichts angelegt"))
    if typer.confirm("Diese Regeln übernehmen und die Kampagne aktivieren?", default=True):
        for pid in drafts:
            registry.confirm(conn, pid, actor=ACTOR)
        typer.secho(f"Kampagne #{campaign_id} ist aktiv.", fg="green")
    else:
        typer.echo("Nicht aktiviert. Später: ./clips campaigns join " + str(campaign_id))


# ---------------------------------------------------------------- Twitch (offizieller Weg) und Ingest

twitch_app = typer.Typer(no_args_is_help=True, help="Twitch-Account verbinden (offizieller Clip-Weg)")
ingest_app = typer.Typer(no_args_is_help=True, help="Quellen für Clips")
app.add_typer(twitch_app, name="twitch")
app.add_typer(ingest_app, name="ingest")


def _twitch_creds() -> tuple[str, str]:
    from clips.core.config import secret

    cid, sec = secret("TWITCH_CLIENT_ID"), secret("TWITCH_CLIENT_SECRET")
    if not cid or not sec:
        _fail(RuntimeError("TWITCH_CLIENT_ID/TWITCH_CLIENT_SECRET fehlen in .env"))
    return cid, sec


@twitch_app.command("connect")
def twitch_connect(no_browser: bool = typer.Option(False, "--no-browser", help="Link nur ausgeben")) -> None:
    """Einmalig: deinen Twitch-Account verbinden. Der Browser öffnet sich, bitte dort bestätigen."""
    import httpx

    from clips.ingest import official_twitch as ot

    cfg, _ = _ctx()
    cid, sec = _twitch_creds()
    typer.echo("Browser öffnet sich – bei Twitch anmelden und „Autorisieren“ klicken …")
    with httpx.Client(timeout=30) as http:
        try:
            data = ot.connect_interactive(cfg, http, cid, sec, open_browser=not no_browser,
                                          show_url=lambda u: typer.echo(f"LINK {u}"))
        except Exception as exc:
            _fail(exc)
    typer.secho(f"Verbunden als {data['login']}. Streamer tragen dich als Editor ein: {data['login']}", fg="green")


@twitch_app.command("check-editor")
def twitch_check_editor(login: str) -> None:
    """Prüft, ob dein Account beim Streamer als Editor eingetragen ist."""
    import httpx

    from clips.discovery.twitch import TwitchClient
    from clips.ingest import official_twitch as ot

    cfg, _ = _ctx()
    cid, sec = _twitch_creds()
    with httpx.Client(timeout=30) as http:
        users = TwitchClient(cid, sec, http).get("/users", [("login", login)]).get("data") or []
        if not users:
            _fail(RuntimeError(f"Twitch-Kanal {login} nicht gefunden"))
        result = ot.EditorClient(cfg, http, cid, sec).is_editor(users[0]["id"])
    typer.echo({True: f"Ja – du bist Editor bei {login}.", False: f"Nein – bei {login} bist du (noch) kein Editor.",
                None: f"{login} hat noch keine Clips, Prüfung erst nach dem ersten Clip möglich."}[result])


@ingest_app.command("add-file")
def ingest_add_file(
    streamer: str = typer.Argument(..., help="plattform:login"),
    path: Path = typer.Argument(...),
    recorded_at: str = typer.Option(..., help="Wanduhrzeit des ersten Bilds, z. B. 2026-11-19T20:15"),
) -> None:
    """Footage, das eine Kampagne bereitstellt (oder Testvideo), als Quelle anlegen."""
    from clips.ingest import local_file

    cfg, conn = _ctx()
    try:
        s = registry.find_streamer(conn, streamer)
        sid = local_file.register(conn, cfg, s["id"], path.expanduser(), _when(recorded_at, cfg.timezone))
    except Exception as exc:
        _fail(exc)
    typer.echo(f"Quelle #{sid} angelegt.")


@ingest_app.command("scan")
def ingest_scan(stream_id: int = typer.Argument(..., help="Quelle (streams.id)")) -> None:
    """Footage per Transkript nach Momenten durchsuchen (läuft in der Pipeline, Ergebnis per Telegram)."""
    from clips.ingest.inbox import TRANSCRIPT_SCAN_JOB

    _cfg, conn = _ctx()
    if not conn.execute("SELECT 1 FROM streams WHERE id = ?", (stream_id,)).fetchone():
        _fail(ValueError(f"Quelle #{stream_id} gibt es nicht"))
    jobs.enqueue(conn, TRANSCRIPT_SCAN_JOB, {"stream_id": stream_id})
    typer.echo(f"Transkript-Scan für Quelle #{stream_id} eingereiht.")


# ---------------------------------------------------------------- Bild-Karussells

@campaigns_app.command("submissions")
def campaigns_submissions(campaign_id: int, open_: bool = typer.Option(True, "--open/--closed")) -> None:
    """Einreichen bei der Börse an/aus. Aus = weiter posten, aber keine Einreichungs-Aufforderung in Telegram."""
    cfg, conn = _ctx()
    conn.execute("UPDATE campaigns SET submissions_open = ? WHERE id = ?", (int(open_), campaign_id))
    typer.echo(f"Kampagne #{campaign_id}: Einreichen {'an' if open_ else 'aus'}.")


carousel_app = typer.Typer(no_args_is_help=True, help="Bild-Karussells (Kanalvorstellung) erzeugen und freigeben")
app.add_typer(carousel_app, name="carousel")


@carousel_app.command("make")
def carousel_make(
    slug: str = typer.Option("launch", help="Kurzname, z. B. launch"),
    lang: list[str] = typer.Option(["de", "en"], help="Sprachen"),
    send: bool = typer.Option(True, help="Gleich per Telegram zur Freigabe schicken"),
) -> None:
    """Karussell rendern (5 Bilder, nahtloses Panorama) und zur Freigabe an Telegram schicken."""
    import asyncio

    from clips.carousel import review
    from clips.core.config import secret

    cfg, conn = _ctx()
    for code in lang:
        try:
            cid = review.create(conn, cfg, slug, code)
        except Exception as exc:
            _fail(exc)
        typer.echo(f"Karussell #{cid} ({code}) unter {cfg.data_path / 'carousels' / f'{slug}-{code}'}")
        if send:
            asyncio.run(review.send(conn, secret("TELEGRAM_BOT_TOKEN"), int(secret("TELEGRAM_CHAT_ID")), cid))
            typer.echo("  per Telegram zur Freigabe geschickt.")


@carousel_app.command("radar")
def carousel_radar(send: bool = typer.Option(True, help="Vorschläge per Telegram schicken (sonst nur ausgeben)")) -> None:
    """Themenradar sofort ausführen: drei Post-Ideen aus Twitch-Daten, Knopf „Bauen“ in Telegram (Pipeline baut)."""
    import asyncio

    import httpx
    from telegram import Bot

    from clips.core.config import secret
    from clips.discovery.twitch import TwitchClient
    from clips.editor.llm import LLM
    from clips.core.telegram import keyboard
    from clips.radar import run as radar

    cfg, conn = _ctx()
    token, chat = secret("TELEGRAM_BOT_TOKEN"), secret("TELEGRAM_CHAT_ID")

    async def notify(text: str, buttons: list[tuple[str, str]]) -> None:
        typer.echo(text + "\n")
        if send:
            async with Bot(token) as bot:
                await bot.send_message(chat_id=int(chat), text=text, reply_markup=keyboard(buttons))

    with httpx.Client(timeout=30) as http:
        twitch = TwitchClient(secret("TWITCH_CLIENT_ID"), secret("TWITCH_CLIENT_SECRET"), http)
        try:
            asyncio.run(radar.run(conn, cfg, twitch, LLM(conn, cfg), notify))
        except Exception as exc:
            _fail(exc)


@carousel_app.command("post")
def carousel_post(
    carousel_id: int = typer.Argument(...),
    dry_run: bool = typer.Option(False, "--dry-run", help="Nur Zernio-Probelauf, nichts posten"),
) -> None:
    """Freigegebenes Karussell sofort posten (nur Konten derselben Sprache)."""
    import asyncio

    import httpx

    from clips.carousel import publish
    from clips.core.config import secret
    from clips.publish.zernio import ZernioClient

    cfg, conn = _ctx()

    async def echo(text: str, _buttons) -> None:
        typer.echo(text)

    zc = ZernioClient(secret("ZERNIO_API_KEY"), httpx.Client(timeout=60))
    for line in asyncio.run(publish.publish(conn, cfg, zc, carousel_id, echo, dry_run=dry_run)) if dry_run else []:
        typer.echo(line)
    if not dry_run:
        asyncio.run(publish.publish(conn, cfg, zc, carousel_id, echo))


# ---------------------------------------------------------------- Autostart (launchd)

service_app = typer.Typer(no_args_is_help=True, help="Autostart auf dem Mac (launchd)")
app.add_typer(service_app, name="service")


@service_app.command("install")
def service_install() -> None:
    """Pipeline startet beim Anmelden automatisch und nach einem Absturz neu."""
    import subprocess

    from clips.core import maintenance as m

    cfg, _ = _ctx()
    (cfg.data_path / "logs").mkdir(parents=True, exist_ok=True)
    m.PLIST.parent.mkdir(parents=True, exist_ok=True)
    m.PLIST.write_bytes(m.plist_content(cfg))
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{m.LABEL}"], capture_output=True)
    r = subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(m.PLIST)], capture_output=True, text=True)
    if r.returncode != 0:
        _fail(RuntimeError(r.stderr.strip() or "launchctl bootstrap fehlgeschlagen"))
    typer.secho("Autostart eingerichtet, Pipeline läuft jetzt im Hintergrund.", fg="green")


@service_app.command("uninstall")
def service_uninstall() -> None:
    import subprocess

    from clips.core import maintenance as m

    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{m.LABEL}"], capture_output=True)
    m.PLIST.unlink(missing_ok=True)
    typer.echo("Autostart entfernt, Pipeline gestoppt.")


@service_app.command("status")
def service_status() -> None:
    import subprocess

    from clips.core import maintenance as m

    r = subprocess.run(["launchctl", "print", f"gui/{os.getuid()}/{m.LABEL}"], capture_output=True, text=True)
    if r.returncode != 0:
        typer.echo("Autostart nicht eingerichtet.")
        return
    state = next((ln.strip() for ln in r.stdout.splitlines() if ln.strip().startswith("state =")), "state = ?")
    pid = next((ln.strip() for ln in r.stdout.splitlines() if ln.strip().startswith("pid =")), "")
    typer.echo(f"Autostart eingerichtet · {state} {pid}")


# ---------------------------------------------------------------- Konten (Zernio)

accounts_app = typer.Typer(no_args_is_help=True, help="Social-Konten aus Zernio")
app.add_typer(accounts_app, name="accounts")


@accounts_app.command("sync")
def accounts_sync() -> None:
    """Verbundene Konten aus Zernio übernehmen (Sprache aus dem Profilnamen EN/DE)."""
    import httpx

    from clips.core.config import secret
    from clips.publish.publisher import sync_accounts
    from clips.publish.zernio import ZernioClient

    _, conn = _ctx()
    key = secret("ZERNIO_API_KEY")
    if not key:
        _fail(RuntimeError("ZERNIO_API_KEY fehlt in .env"))
    with httpx.Client(timeout=60) as http:
        try:
            n = sync_accounts(conn, ZernioClient(key, http))
        except Exception as exc:
            _fail(exc)
    typer.echo(f"{n} Konten übernommen.")
    accounts_list()


@accounts_app.command("list")
def accounts_list() -> None:
    _, conn = _ctx()
    for a in conn.execute("SELECT * FROM accounts ORDER BY language, platform"):
        typer.echo(f"#{a['id']:>2} {a['platform']:<10} {a['language']}  {a['handle']}  (Profil {a['profile_name'] or '-'}, {a['status']})")


@accounts_app.command("set-paid-label")
def accounts_set_paid_label(account_id: int, on: bool = typer.Option(True, "--on/--off")) -> None:
    """Instagram: Label „Bezahlte Partnerschaft“ setzen (nur wenn in Zernio über Facebook Login verbunden)."""
    _, conn = _ctx()
    conn.execute("UPDATE accounts SET paid_label_ok = ? WHERE id = ?", (int(on), account_id))
    typer.echo("Gespeichert.")


@accounts_app.command("set-language")
def accounts_set_language(account_id: int, language: str = typer.Argument(..., help="de | en")) -> None:
    _, conn = _ctx()
    if language not in ("de", "en"):
        _fail(RuntimeError("Sprache de oder en"))
    conn.execute("UPDATE accounts SET language = ? WHERE id = ?", (language, account_id))
    typer.echo("Gespeichert.")


# ---------------------------------------------------------------- Discovery

discovery_app = typer.Typer(no_args_is_help=True, help="Live-Streams finden und priorisieren")
app.add_typer(discovery_app, name="discovery")


@discovery_app.command("poll")
def discovery_poll() -> None:
    """Einmal Twitch/Kick abfragen; Meldungen erscheinen hier statt in Telegram."""
    import httpx

    from clips.discovery import run as disc

    cfg, conn = _ctx()

    async def show(text: str, buttons: list[tuple[str, str]]) -> None:
        typer.echo("---\n" + text)

    with httpx.Client(timeout=30) as http:
        d = disc.Discovery.from_env(cfg, http)
        typer.echo(f"Twitch: {'ja' if d.twitch else 'keine Zugangsdaten'} · Kick: {'ja' if d.kick else 'keine Zugangsdaten'}")
        tw, kk = disc.register_logins(conn)
        fetched = d.fetch(tw, kk)
        stats = asyncio.run(disc.process(conn, cfg, fetched, show))
    typer.echo(f"Twitch-Spiel-ID: {d._game_id} · Kick-Kategorien: {d._kick_categories}")
    typer.echo(f"=== Register live {stats['live']}, erlaubt {stats['eligible']}, "
               f"Outreach-Kandidaten {stats['outreach']} (von {len(fetched.outreach)} GTA-Streams), Fehler {fetched.errors}")


@discovery_app.command("watchlist")
def discovery_watchlist() -> None:
    from clips.discovery.run import watchlist

    cfg, conn = _ctx()
    for r in watchlist(conn, 20):
        typer.echo(f"{r['priority']:>10.1f}  {r['platform']}:{r['login']}  {r['viewer_count']} Zuschauer  "
                   f"Erlaubnis #{r['eligible_permission_id']} ({r['ingest_mode']})")


@discovery_app.command("outreach")
def discovery_outreach() -> None:
    """Outreach-CSV jetzt schreiben (sonst täglich um 10 Uhr)."""
    from clips.discovery import outreach

    from clips.editor.llm import LLM
    from clips.ingest import tokens

    cfg, conn = _ctx()
    editor = tokens.load(cfg, "twitch-editor") or {}
    path, rows, messages = outreach.export(conn, cfg, llm=LLM(conn, cfg), andy_twitch=editor.get("login"))
    if not path:
        typer.echo("Keine neuen Kandidaten.")
        return
    typer.echo(outreach.summary(path, rows))
    for r in rows[:15]:
        typer.echo(f"\n--- {r['display_name']} · {outreach.channel_url(r['platform'], r['login'])}\n{messages[r['id']]}")


if __name__ == "__main__":
    app()
