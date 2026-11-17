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

## Kampagne beitreten und aktivieren (alles in Telegram)
1. Telegram-Meldung → Link öffnen → bei Content Rewards „Join Campaign“.
2. In Telegram „Beigetreten“ tippen → die Pipeline liest die Regeln selbst von der Kampagnenseite.
3. Zusammenfassung prüfen → „Aktivieren“ (oder „Verwerfen“).
4. Fragt die Pipeline nach etwas (z. B. versteckte Regeln nach dem Beitritt): einfach als Text oder Screenshot antworten.
5. Kampagne mit bereitgestelltem Material: Dateien herunterladen und in `data/inbox/kampagne-<Nr>/` legen
   (Finder: Gehe zu Ordner → `/Users/andy/Developer/gta6-clips/data/inbox`). Die Pipeline sucht die Highlights selbst.
Im Terminal geht dasselbe mit `./clips campaigns join <Nr>`. Liste der Treffer: `./clips campaigns list`

## Zusage eines Streamers eintragen (Telegram, empfohlen)
Screenshot der Antwort in Telegram schicken, Bildunterschrift: `zusage twitch:<kanal>` (oder `kick:<kanal>`).
Die Pipeline prüft, ob es eine klare Zustimmung ist, liest Einschränkungen aus und schickt „Aktivieren“/„Verwerfen“.

## Outreach
Projekt-Postfach: **leonidas.clips96@gmail.com** (in Chrome `mail.google.com/mail/u/1/`). Nie das private Konto verwenden.
Täglich 10 Uhr kommen bis zu 15 Karten in Telegram: Kanal, Link, Kontakt-Hinweis und fertige Nachricht
(Codeblock antippen = kopiert). Nach dem Senden „Angeschrieben“ tippen. Sofort erzeugen: `./clips discovery outreach`.
Versendet wird nie automatisch.

## Direkte Erlaubnis im Terminal eintragen (Alternative)
1. Falls neu: `./clips rights add-streamer twitch <login> --language de`
2. Entwurf mit Nachweis:
   ```
   ./clips rights add-permission twitch:<login> --kind direct_written \
     --targets tiktok,youtube,instagram --languages de --ingest official,recorder \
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
