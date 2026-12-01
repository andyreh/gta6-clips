# GTA-6-Clip-Pipeline

## Zuerst lesen
- `01_KONZEPT.md` – Recherche und Begründungen (das Warum)
- `02_HANDOFF_CLAUDE_CODE.md` – Bauanleitung, verbindlich (das Was und Wie)
- `docs/STATUS.md` – aktueller Stand; zu Beginn jeder Session lesen, am Ende aktualisieren
- `docs/DECISIONS.md` – getroffene Entscheidungen und Abweichungen von der Recherche

## Harte Regeln (Details: Handoff, Abschnitt 1)
- Rechte-Gate ist fail-closed: kein Ingest, Render oder Post ohne bestätigten Eintrag in `permissions`.
- Nicht bauen: Account-Erstellung, gekaufte Views, Browser-Automatisierung von Kampagnen-Dashboards, Sperrumgehung, Massen-DMs.
- Bezahlte Clips immer mit Werbekennzeichnung.
- Keine Cutscenes, Spoiler, Leaks, Lizenzmusik; keine grafische Gewalt in den ersten 15 Sekunden.
- Kein Download von YouTube-Streams. Der streamlink-Mitschnitt bleibt aus, solange `ingest.allow_recorder` nicht ausdrücklich von Andy auf true gesetzt wurde.
  Ausnahmen nur mit Andys ausdrücklicher Freigabe je Kampagne (`ingest.youtube_campaign_exceptions`, `scripts/youtube_live.py`): Kampagne 14 (einmalig, ein Video), Kampagne 124 (Tomo, alle Streams/Videos solange aktiv; 18.11.); seit 18.11. abends alle aktiven Kampagnen (`ingest.youtube_all_campaigns`, Andy: „automatisiere das konstant für alle Streamer“). Ohne Kampagne bleibt YouTube tabu.
- Geheimnisse nur in `.env`. Diese Datei nie lesen, ausgeben oder committen; mit `.env.example` arbeiten.
- Nichts auf echten Konten posten, bevor Andy es in dieser Session ausdrücklich freigibt. Tests laufen gegen Testkonten oder mit privater Sichtbarkeit.

## Arbeitsweise
- Reihenfolge laut Bauplan (Handoff, Abschnitt 9). Ein Meilenstein nach dem anderen.
- Nach jedem Meilenstein: Tests grün, `git commit`, `docs/STATUS.md` aktualisieren, drei Zeilen Stand an Andy.
- Bei jeder neuen Entwicklung (Meilenstein, Entscheidung, Erkenntnis) auch die Projektnotiz im Second Brain aktualisieren: `~/Library/Mobile Documents/iCloud~md~obsidian/Documents/Second Brain/03 Projects/GTA 6 Clips/GTA 6 Clips.md`. Vorher die Vault-Regeln in `Second Brain/CLAUDE.md` beachten: „Aktueller Stand“ mit Datum überschreiben, neue Einträge oben in „Log“, Entscheidungen und Erkenntnisse datiert ergänzen, alltagsnah formuliert wie in der Tandem-Notiz.
- Nach jedem Meilenstein und jeder Code-Änderung zusätzlich: `git push` (privates Repo github.com/andyreh/gta6-clips) und `uv run python scripts/second_brain_doc.py` (schreibt `03 Projects/GTA 6 Clips/Code-Dokumentation.md` neu). Beides hält Andy ausdrücklich aktuell (01.12.).
- Fakten aus der Prüfliste (Handoff, Abschnitt 11) gegen offizielle Doku verifizieren, bevor Code darauf aufbaut.
- Im laufenden Betrieb der Pipeline nur Haiku und Sonnet verwenden, kein Opus.
- Antworten an Andy auf Deutsch, kurz, Ergebnis zuerst.

## Befehle
- Tests: `uv run pytest`
- Start: `docker compose up -d`
- Logs: `docker compose logs -f`
