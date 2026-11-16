# Runbook

Alle Befehle im Terminal im Projektordner: `cd /Users/andy/Developer/gta6-clips`. Jeder Befehl beginnt mit `./clips`.

## Start / Stopp
- Autostart einrichten (läuft dann im Hintergrund, auch nach Neustart des Macs): `./clips service install`
- Zustand: `./clips service status` · `./clips status`
- Autostart entfernen und stoppen: `./clips service uninstall`
- Ohne Autostart (Fenster offen lassen): `./clips run`, Stopp mit Strg + C
- Logs: `data/logs/pipeline.log`

## Telegram
- `/status` Zustand · `/rights` Erlaubnisse
- `/pause` Posten anhalten · `/resume` weiter
- `/stop` Notbremse (bleibt nach Neustart aktiv) → lösen mit `/resume` und Knopf „Notbremse lösen“
- `/review` Freigabe-Modus (jeder Clip kommt vorher zu dir) · `/auto` Automatik
- Knöpfe: Kampagne „Beigetreten“/„Ignorieren“, Clip „Freigeben“/„Ablehnen“, „Eingereicht“

## Konten verbinden (einmalig, nach Zernio-Einrichtung)
1. `ZERNIO_API_KEY` in `.env` eintragen.
2. `./clips accounts sync` → zeigt alle Konten mit Sprache. Falsche Sprache: `./clips accounts set-language <Nr> de`

## Twitch-Account verbinden (für deutsche Streamer per Editor-Rolle)
1. `./clips twitch connect` → Browser öffnet sich → bei Twitch bestätigen.
2. Streamer trägt dich als Editor ein. Prüfen: `./clips twitch check-editor <login>`

## Kampagne nach dem Beitritt aktivieren
`./clips campaigns join <Nr>` → Regeln aus dem Briefing eintragen → am Ende bestätigen.
Liste der Treffer: `./clips campaigns list`

## Direkte Erlaubnis eines Streamers eintragen
1. Falls neu: `./clips rights add-streamer twitch <login> --language de`
2. Entwurf mit Nachweis:
   ```
   ./clips rights add-permission twitch:<login> --kind direct_written \
     --targets tiktok,youtube,instagram --languages de --ingest official \
     --evidence ~/Desktop/zusage.png
   ```
   `--translation` / `--compilation` nur, wenn ausdrücklich erlaubt.
3. Aktivieren (nur Andy): `./clips rights confirm <Nr>`

## Widerruf / Löschaufforderung
1. Telegram `/stop`
2. `./clips rights block twitch:<login> --reason "Löschaufforderung"`
3. Gepostete Clips auf den Plattformen löschen.

## Testbetrieb und echtes Posten
`config/config.yaml` → `publish.live`. Bei `false`: YouTube privat, TikTok nur Entwurf, Instagram übersprungen.
Auf `true` erst, wenn Andy echtes Posten freigibt.

## Störungen
- Platte voll: Mitschnitt pausiert automatisch unter 8 % frei (Telegram-Meldung). Speicher freimachen, läuft von selbst weiter.
- Tageslimit Claude (3 €) erreicht: Telegram-Meldung; Erhöhung in `config.yaml` → `costs.daily_limit_eur`.
- Backups: `data/backups/` (täglich 4 Uhr, 7 Stück).
