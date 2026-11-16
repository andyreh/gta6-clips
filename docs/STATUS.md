# Status

Stand: Di, 17.11.2026, kurz nach Mitternacht · Release: Do, 19.11.2026, 00:00 Uhr

## Erledigt
- Block 1: Prüfliste V1–V12, D1–D7 entschieden, Q25 bewertet, M0 Fundament, M1 Rechte-Register.
- D2: Mitschnitt freigegeben, **nur für Kampagnen-Erlaubnisse** (`allow_recorder: true`).
- Betrieb nativ auf dem Mac statt Docker (Hardware-Encoder, weniger RAM).
- Bot läuft mit echten Zugangsdaten und hat „Pipeline gestartet“ zugestellt.
- **M2 Kampagnen-Monitor:** Content Rewards + clyper.io alle 30 min, Telegram-Treffer mit Knöpfen
  „Beigetreten“/„Ignorieren“, `clips campaigns join <id>` (Regeln eintragen → Erlaubnis → aktivieren),
  erschöpfte Kampagnen stoppen das Posting. Erster Live-Lauf: 87 Einträge, 4 Meldungen.
- **M3 Discovery:** Twitch (live geprüft, Spiel-ID 1867279146) und Kick (wartet auf Zugangsdaten), Abgleich mit
  Register, Priorität, „LIVE + erlaubt“-Meldungen, Watchlist für den Ingest, Outreach-CSV täglich 10 Uhr.
- 72 Tests grün.

- Notbremse abgenommen: `/stop` aus Telegram blieb nach Neustart aktiv (17.11.).
- Kampagnen-Treffer verlinken direkt auf `contentrewards.com/c/campaigns/<id>`.
- Projektnotiz im Second Brain angelegt (`03 Projects/GTA 6 Clips`), wird laufend mitgepflegt.

## Nicht geprüft
- Kick-Discovery gegen die echte API (Zugangsdaten fehlen noch).

## Nächster Schritt (Block 2, Di)
- M4 Ingest: `local_file`, `official_twitch`, `recorder` (streamlink-Ringpuffer, 60-s-Segmente, 3 parallel), Plattenwächter.
- M5 Signale: Audio-Lautheit + Twitch-Zuschauer-Clips, danach Chat; Kandidaten.
- OAuth-Onboarding für Streamer mit direkter Erlaubnis (Twitch).

## Blocker / Wartet auf Andy
- Notbremse lösen: in Telegram `/resume` → Knopf „Notbremse lösen“.
- Groq, Kick, Zernio, 6 Accounts, Content Rewards bis Di-Abend (`docs/EINRICHTUNG.md`).

## Meilensteine
| Meilenstein | Status |
|---|---|
| M0 Fundament | fertig und abgenommen |
| M1 Rechte-Register | fertig (OAuth-Onboarding → Block 2) |
| M2 Kampagnen-Monitor | fertig (streamclipping.ai fehlt) |
| M3 Discovery | fertig (Kick ungetestet live) |
| M4 Ingest | offen |
| M5 Signale | offen |
| M6 Redaktion | offen |
| M7 Renderer | offen |
| M8 Gate | offen |
| M9 Publisher | offen |
| M10 Analytics | später |
| M11 Betrieb | Runbook begonnen, launchd in Block 4 |
