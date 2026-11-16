# Status

Stand: Mo, 16.11.2026, spät abends · Release: Do, 19.11.2026, 00:00 Uhr

## Erledigt
- Prüfliste V1–V12 geprüft → `docs/DECISIONS.md`.
- D1–D7 beantwortet (D2 noch offen, siehe unten).
- Open-Source-Projekt Q25 bewertet: nur Ideenquelle, kein Code übernommen.
- **M0 Fundament:** Config (pydantic), SQLite WAL + Migrationen (volles Schema), Job-Tabelle mit 5 Versuchen
  und exponentiellem Abstand, JSON-Logs mit Schwärzung von Geheimnissen, Kostenzähler + Kostenbremse
  (3 €/Tag, danach nur Vorfilter, ab 4,50 € nichts mehr; Opus gesperrt), Telegram-Bot (`/status`, `/pause`,
  `/resume`, `/stop`, `/rights`, Freigabe-Knöpfe, Tagesbericht 21 Uhr), persistente Notbremse, Dockerfile + Compose.
- **M1 Rechte-Register:** `rights.check` fail-closed, CLI (`add-streamer`, `add-permission`, `confirm`, `revoke`,
  `block`, `list`, `import`), Nachweis per SHA-256 nach `data/evidence/`, Seed mit 21 Streamern (alle watch/blocked).
- 50 Tests grün (`uv run pytest`). Lokal: DB angelegt, Seed importiert, `clips status` läuft.
- ffmpeg-full (mit libass) per Homebrew installiert: `/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg`.
- Anleitungen: `docs/EINRICHTUNG.md` (Accounts, Schlüssel), `docs/RUNBOOK.md` (Betrieb).

## Nicht geprüft
- Bot-Abnahme („Bot antwortet“): Telegram-Token fehlt noch. Docker-Build ungetestet (für den Mac-Betrieb nicht nötig).

## Nächster Schritt (Block 2, Di)
- M2 Kampagnen-Monitor (Content Rewards, clyper.io; streamclipping.ai vorher prüfen).
- M3 Discovery (Twitch Helix, Kick v2), Outreach-CSV.
- M4 Ingest (`local_file`, `official_twitch`; `recorder` nur hinter Schalter), OAuth-Onboarding Twitch.
- M5 Signale (Audio + Zuschauer-Clips, danach Chat).

## Blocker / Wartet auf Andy
- **D2**: ausdrückliches Ja/Nein zum streamlink-Mitschnitt.
- `.env`: Telegram, Anthropic, Twitch heute; Groq, Kick, Zernio bis Di (Anleitung `docs/EINRICHTUNG.md`).
- Ruhezustand aus (Docker entfällt: Betrieb nativ auf dem Mac, launchd in Block 4).
- 6 Accounts + Zernio + Content Rewards bis Di-Abend.

## Meilensteine
| Meilenstein | Status |
|---|---|
| M0 Fundament | fertig (Bot-Abnahme offen bis Token da) |
| M1 Rechte-Register | fertig (OAuth-Onboarding → Block 2) |
| M2 Kampagnen-Monitor | offen |
| M3 Discovery | offen |
| M4 Ingest | offen |
| M5 Signale | offen |
| M6 Redaktion | offen |
| M7 Renderer | offen |
| M8 Gate | offen |
| M9 Publisher | offen |
| M10 Analytics | später |
| M11 Betrieb | Runbook begonnen |
