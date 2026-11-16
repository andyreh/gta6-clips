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
- Geheimnisse nur in `.env`. Diese Datei nie lesen, ausgeben oder committen; mit `.env.example` arbeiten.
- Nichts auf echten Konten posten, bevor Andy es in dieser Session ausdrücklich freigibt. Tests laufen gegen Testkonten oder mit privater Sichtbarkeit.

## Arbeitsweise
- Reihenfolge laut Bauplan (Handoff, Abschnitt 9). Ein Meilenstein nach dem anderen.
- Nach jedem Meilenstein: Tests grün, `git commit`, `docs/STATUS.md` aktualisieren, drei Zeilen Stand an Andy.
- Fakten aus der Prüfliste (Handoff, Abschnitt 11) gegen offizielle Doku verifizieren, bevor Code darauf aufbaut.
- Im laufenden Betrieb der Pipeline nur Haiku und Sonnet verwenden, kein Opus.
- Antworten an Andy auf Deutsch, kurz, Ergebnis zuerst.

## Befehle
- Tests: `uv run pytest`
- Start: `docker compose up -d`
- Logs: `docker compose logs -f`
