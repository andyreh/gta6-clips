# Status

Stand: Mi, 18.11.2026, nachts · Release: Do, 19.11.2026, 00:00 Uhr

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
- 138 Tests grün.

- Zernio live geprüft (18.11.): TikTok EN und Instagram EN verbunden und übernommen; TikTok-Probelauf „Account can publish now“ (öffentlich möglich, kein Business-Nachweis nötig). Instagram per Instagram-Login → Partnerschafts-Label aus.
- Logo und Banner unter `assets/branding/` (Banner zusätzlich 2560×1440 für YouTube).
- 18.11. nachts: Twitch verbunden (dave_thompson96). Kampagne-14-Footage (IShowSpeed, 2:53 h) läuft durch die Pipeline; neuer Transkript-Scan liefert die Kandidaten, Schwelle für Kampagnen testweise 60.
- 30 weitere Outreach-Entwürfe im Projektpostfach (große deutsche Kanäle), DM-Vorlagen (`docs/OUTREACH_VORLAGEN.md`), Vorschlag zum Lockern der Regeln (`docs/VORSCHLAG_REGELN.md`).
- Bild-Karussell „Noch 1 Tag“ DE und EN in Telegram zur Freigabe.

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
- Kampagne 14: Testclips in Telegram ansehen und freigeben oder ablehnen.
- Karussells DE/EN in Telegram freigeben oder Änderungen im Chat nennen.
- 30 neue Mail-Entwürfe prüfen und senden; Regel-Vorschlag besprechen.
- Outreach-Karten abarbeiten, Zusagen als Screenshot schicken.
- Autostart einrichten (`./clips service install`) – Freigabe offen.
- Content Rewards: Social-Konten verifizieren.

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
