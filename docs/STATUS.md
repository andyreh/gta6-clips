# Status

Stand: Di, 17.11.2026 · Release: Do, 19.11.2026, 00:00 Uhr

## Erledigt
- Block 1: Prüfliste, D1–D7, M0 Fundament (Notbremse abgenommen), M1 Rechte-Register.
- **M2 Kampagnen-Monitor** (Content Rewards + clyper.io, direkte Links, `./clips campaigns join`).
- **M3 Discovery** Twitch und Kick live geprüft (Kick-Kategorie „Grand Theft Auto VI (GTA)“, ID 13155), Outreach-CSV 10 Uhr.
- **M4 Ingest:** Mitschnitt (nur Kampagnen, D2), offizieller Twitch-Weg per Editor-Rolle für deutsche Streamer, lokale Dateien, Plattenwächter.
- **M5 Signale:** Chat (live geprüft), Lautheit, Zuschauer-Clips, Fusion; Abnahme bestanden.
- **M6 Redaktion:** Haiku-Vorfilter, Sonnet-Chefredakteur mit Standbildern, Live-Probe erfolgreich; Groq-Transkription live geprüft.
- **M7 Renderer:** drei Layouts, Wort-Captions, Hook, Credit, „Werbung“, −14 LUFS; Abnahme bestanden (6–15 s je Clip).
- **M8 Gate:** 11 Prüfungen, Freigabe per Telegram-Video, `/auto` und `/review`.
- **M9 Publisher:** Zernio-Adapter, Takt/Warm-up/Ruhezeiten, Einreichung per Telegram mit Frist; Testbetrieb (`publish.live: false`).
- **M11 Betrieb:** launchd-Autostart (`./clips service install`), Log-Rotation, tägliches Backup, Runbook.
- Andy: Kampagne 14 (Expedia × IShowSpeed) beigetreten; Groq und Kick eingerichtet.
- Kampagnen-Regeln werden automatisch ausgelesen (Telegram: Beigetreten → Aktivieren); Kampagne 14 als Entwurf bereit, Footage-Ordner `data/inbox/kampagne-14`.
- D2 erweitert: Mitschnitt auch bei schriftlicher Zusage; Zusage per Screenshot in Telegram; Outreach-Karten mit fertiger Nachricht (kein automatischer Versand).
- 132 Tests grün.

- Zernio live geprüft (18.11.): TikTok EN und Instagram EN verbunden und übernommen; TikTok-Probelauf „Account can publish now“ (öffentlich möglich, kein Business-Nachweis nötig). Instagram per Instagram-Login → Partnerschafts-Label aus.
- Logo und Banner unter `assets/branding/` (Banner zusätzlich 2560×1440 für YouTube).

## Nicht geprüft
- Echter Post über Zernio (bisher nur Upload + Probelauf).
- Offizieller Twitch-Weg live (braucht `./clips twitch connect` und einen Streamer mit Editor-Rolle).
- Mitschnitt mit echtem Stream (erst mit aktiver Kampagnen-Erlaubnis für einen Twitch/Kick-Streamer).
- Ende-zu-Ende an einem echten GTA-6-Moment (ab Release).

## Nächster Schritt
- Mi: Zernio + Konten verbinden → `./clips accounts sync` → Ende-zu-Ende-Test im Testbetrieb (YouTube privat, TikTok Entwurf).
- Danach Andys Freigabe für echtes Posten (`publish.live: true`).
- Nach dem Launch: übersetzte Varianten, M10 Analytics und Lernschleife, streamclipping.ai.

## Blocker / Wartet auf Andy
- **Zernio: DE-Konten (TikTok, Instagram) und beide YouTube-Kanäle nachverbinden** (je 6 $/Monat) – ohne DE-Konten keine Clips deutscher Streamer.
- Instagram EN: Anzeigename „GTA VI Clips“ → „Leonida Clips“ (Markenrecht); nach Facebook-Freischaltung über Facebook Login neu verbinden.
- Kampagne 14: Material in `data/inbox/kampagne-14` legen (aktiv ist sie).
- Outreach-Karten abarbeiten, Zusagen als Screenshot schicken.
- Autostart einrichten (`./clips service install`) – Freigabe offen.
- Zernio, sechs Konten, Content Rewards (Social-Konten verifizieren), Twitch-Account verbinden.
- Outreach an deutsche Streamer mit Bitte um Editor-Rolle.

## Meilensteine
| Meilenstein | Status |
|---|---|
| M0 Fundament | fertig und abgenommen |
| M1 Rechte-Register | fertig |
| M2 Kampagnen-Monitor | fertig (streamclipping.ai fehlt) |
| M3 Discovery | fertig, live geprüft |
| M4 Ingest | fertig (live erst mit Erlaubnis) |
| M5 Signale | fertig, abgenommen |
| M6 Redaktion | fertig, API live geprüft |
| M7 Renderer | fertig, abgenommen |
| M8 Gate | fertig |
| M9 Publisher | fertig (Zernio live ungetestet, Testbetrieb) |
| M10 Analytics | nach dem Launch |
| M11 Betrieb | fertig (Autostart wartet auf Freigabe) |
