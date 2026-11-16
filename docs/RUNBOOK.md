# Runbook

Alle Befehle im Terminal im Projektordner `/Users/andy/Developer/gta6-clips` ausführen.

## Start / Stopp
- Starten (Docker Desktop muss laufen): `docker compose up -d --build`
- Logs: `docker compose logs -f`
- Anhalten: `docker compose down`
- Ohne Docker (Entwicklung): `uv run clips run`

## Notbremse
- Telegram: `/stop` → sofort keine Posts mehr, bleibt nach Neustart aktiv.
- Lösen: `/resume` → Knopf „Notbremse lösen“. Im Terminal: `uv run clips resume --release-stop`
- Nur pausieren: `/pause`, weiter mit `/resume`.

## Neue Erlaubnis eintragen (z. B. Zusage eines Streamers)
1. Streamer anlegen, falls neu: `uv run clips rights add-streamer twitch <login> --language de`
2. Erlaubnis als Entwurf anlegen (Nachweis ist Pflicht):
   ```
   uv run clips rights add-permission twitch:<login> --kind direct_written \
     --targets tiktok,youtube,instagram --languages de --ingest official \
     --evidence ~/Desktop/zusage.png
   ```
   Einschränkungen des Streamers übernehmen (`--targets`, `--valid-until`, `--footage-from` …).
   `--translation` / `--compilation` nur, wenn ausdrücklich erlaubt.
3. Prüfen und aktivieren (nur Andy): `uv run clips rights confirm <id>`

## Widerruf / Löschaufforderung
1. Telegram `/stop`
2. `uv run clips rights block twitch:<login> --reason "Löschaufforderung"` (Sperrliste + alle Erlaubnisse widerrufen)
3. Bereits gepostete Clips auf den Plattformen löschen.

## Übersicht
- `uv run clips status` · `uv run clips rights list` · `uv run clips rights list --streamers`
- Seed (Start-Whitelist) importieren: `uv run clips rights import` – legt nie aktive Erlaubnisse an.
