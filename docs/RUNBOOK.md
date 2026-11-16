# Runbook

Alle Befehle im Terminal im Projektordner `/Users/andy/Developer/gta6-clips` ausführen.

## Start / Stopp
- Alle Befehle beginnen mit `./clips` im Projektordner (`cd /Users/andy/Developer/gta6-clips`).
- Starten: `./clips run` (Autostart über launchd folgt vor dem Go-live)
- Anhalten: Strg + C im selben Fenster

## Notbremse
- Telegram: `/stop` → sofort keine Posts mehr, bleibt nach Neustart aktiv.
- Lösen: `/resume` → Knopf „Notbremse lösen“. Im Terminal: `./clips resume --release-stop`
- Nur pausieren: `/pause`, weiter mit `/resume`.

## Neue Erlaubnis eintragen (z. B. Zusage eines Streamers)
1. Streamer anlegen, falls neu: `./clips rights add-streamer twitch <login> --language de`
2. Erlaubnis als Entwurf anlegen (Nachweis ist Pflicht):
   ```
   ./clips rights add-permission twitch:<login> --kind direct_written \
     --targets tiktok,youtube,instagram --languages de --ingest official \
     --evidence ~/Desktop/zusage.png
   ```
   Einschränkungen des Streamers übernehmen (`--targets`, `--valid-until`, `--footage-from` …).
   `--translation` / `--compilation` nur, wenn ausdrücklich erlaubt.
3. Prüfen und aktivieren (nur Andy): `./clips rights confirm <id>`

## Widerruf / Löschaufforderung
1. Telegram `/stop`
2. `./clips rights block twitch:<login> --reason "Löschaufforderung"` (Sperrliste + alle Erlaubnisse widerrufen)
3. Bereits gepostete Clips auf den Plattformen löschen.

## Übersicht
- `./clips status` · `./clips rights list` · `./clips rights list --streamers`
- Seed (Start-Whitelist) importieren: `./clips rights import` – legt nie aktive Erlaubnisse an.
