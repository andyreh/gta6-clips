# Status

## Auf Eis (seit 01.12.2026)
Andy hat das Projekt auf unbestimmte Zeit stillgelegt, damit keine API-Kosten mehr entstehen.
- Pipeline gestoppt, Notbremse (`stop`) gesetzt, alle offenen Jobs entfernt, 7 geplante Posts storniert, Wachhalten (caffeinate) beendet.
- Startsperre: Solange die Datei `AUF_EIS` im Projektordner liegt, bricht `./clips run` sofort ab. Kein LaunchAgent, kein Cron, keine geplante Aufgabe eingerichtet.
- Gelöscht: Mitschnitte, gerenderte Clips, Karussell-Bilder, DB-Backups, Logs, Arbeitsordner, Outreach-Listen (CSV), `.venv`, Job-Historie.
- Behalten: Code, Konfiguration, Doku, `data/clips.db` (Rechte-Register mit 50 bestätigten Erlaubnissen, Kampagnen, Posts, Kosten), `data/evidence/` (Zusage-Screenshots), `data/tokens/`, `data/outreach/ANSCHREIBEN.txt`.
- Bilanz 17.11.–01.12.: 5.803 Kandidaten → 67 Clips → 140 Posts (EN: 51 IG, 51 TikTok, 35 YouTube; DE je 1). API-Kosten laut Zähler 72,08 $ ≈ 66,32 € (Sonnet 56,92 $, Groq Whisper 12,46 $, Haiku 2,70 $).

### Reaktivieren
1. Zugänge prüfen bzw. erneuern: Anthropic-Konsole (Limit, Guthaben), Groq, Zernio-Abo und Konten, Twitch-Token, Telegram-Bot (`.env`).
2. `uv sync`, dann `uv run pytest` (zwei Budget-Tests rechnen mit festen Daten, anpassen).
3. Erlaubnisse sichten (`./clips rights`): Kampagnen sind inzwischen meist beendet, Zusagen ggf. neu bestätigen lassen.
4. `AUF_EIS` löschen, `./clips resume --release-stop`, `./clips run`.

Stand: Mi, 18.11.2026, 12 Uhr · Release: Do, 19.11.2026, 00:00 Uhr

## Erledigt
- 21.11., nachmittags: Claude-Limit heute 20 $ ≈ 18,40 € (`costs.extra_eur` 2026-11-21: 8,4 auf die 10 €), Pipeline neu gestartet, 16 übersprungene Kandidaten neu eingereiht.
- 21.11., 13 Uhr: Zwei weitere deutsche Zusagen per Instagram aktiv (direct_written, DE, alle drei Plattformen, Credit twitch.tv/<login>): pimp_cls (Carl, Streamer #40, Erlaubnis #74) und mariundjenson (Mari und Jens, Partner, #41/#75; Zusage als Sprachnachricht, von Andy bestätigt). Damit 9 deutsche Streamer.
- 20.11., 17:10 Uhr: **Bildprüfung vor dem Chefredakteur.** Haiku prüft die sechs Standbilder auf sichtbares GTA-Gameplay (`prompts/bildcheck.md`, `editor.visual_check`), bevor Sonnet bewertet; Absage als `rejected_prefilter` mit „Bildprüfung (<problem>)“. Anlass: heute 455 Sonnet-Aufrufe (8,12 €) für 7 Clips, über die Hälfte der Absagen Menüs/IRL/Facecam/Cutscenes. **Budget-Warnungen** per Telegram bei 50/75/90/100 % und 150 % (Vorfilter-Stopp), alle 5 min geprüft, je Stufe einmal pro Tag (`clips.core.budget_watch`, `costs.warn_at`). Heute einmalig +8 € (18 €, `costs.extra_eur`), 407 übersprungene Kandidaten neu eingereiht. 169 Tests grün.
- 20.11., 8:30 Uhr: **Deutscher Kanal startet.** 7 neue Zusagen per Instagram-DM aktiv (direct_written, DE, TikTok/YouTube/Instagram, Credit twitch.tv/<login>, kein negatives Darstellen): mitra026 (#66), dieserkingphil (#67), xbabyrhi (#68), powie (#69), floydschov (#70), mossi_21 (#71, „immer verlinken“), timvollert (#72). Screenshots unter `data/evidence/`. dieserkingphil live im Mitschnitt, VOD-Backfill lieferte 48 Kandidaten. DE-Konten (IG, TikTok, YouTube) sind in Zernio verbunden.
- 20.11., 1 Uhr: Stau behoben. Ursache: Mac auf Akku (8 %) im Ruhezustand, danach hing ein Redaktions-Job ab 21:52 und blockierte die einzige Job-Warteschlange (Ingest, Signale, Eingang, Kampagnen über 3 h überfällig). Jetzt zwei Spuren (Redaktion/Rendern getrennt vom Rest, `jobs.heavy_kinds`) und 30-min-Zeitlimit pro Job. Schwellen gesenkt auf 60 (eigene) / 50 (Kampagnen), Vorfilter 40; 7 knapp abgelehnte Kampagnen-Momente ohne neue KI-Kosten nachgeprüft und zum Rendern eingestellt. 167 Tests grün.
- 19.11., 16 Uhr: Claude-Tageslimit befristet auf 10 € (19.–21.11., `costs.boost_limit_eur`/`boost_until`), danach automatisch wieder 5,50 €; Chefredakteur-Obergrenze wächst mit (455 statt 250 Aufrufe). Das 5,50-€-Limit war heute um 15:45 erreicht. Pipeline neu gestartet, 166 Tests grün.
- 19.11., 14 Uhr: Kampagne 313: 41 Replays im Eingang; Kandidatenfenster werden am Dateiende begrenzt (8 waren „kein Material“), kurze Dateien (≤ 3 min) gehen als Ganzes an die Redaktion (25 neu). Instagram-Nachfass: 65 DM-Karten mit Profil-Link per Telegram für alle Mail-Kontakte ohne Antwort (`data/outreach/instagram-dm-2026-11-19.csv`), 10 ohne verlinktes Instagram.
- 19.11., 13:15: **Kampagne 313** (Vyro, „GTA VI YouTube Livestream“, 3 $/1.000 Views, TikTok+IG EN) aktiv, Erlaubnis #20: nur Material aus dem frame.io-Ordner von Team Vyro (41 Replays, 5,95 GB), Pflicht-Hashtag #launchdayonYT, Werbekennzeichnung. Wartet darauf, dass Andy die Dateien in `data/inbox/kampagne-313/` legt (automatischer Abruf über die frame.io-API ist gesperrt).
- 19.11., 13 Uhr: **Erste direkte Zusage**: Marvin (twitch:marv_livee, Partner) per Instagram-DM, Erlaubnis #19 aktiv (DE, TikTok/Shorts/Reels, Kanalname sichtbar, keine Long-Form). Seine Live-Streams werden verfolgt, VOD-Backfill gilt jetzt auch für schriftliche Zusagen (1 Moment aus dem GTA-Stream vom 18.11.). Telegram: Screenshot-Download mit Wiederholung, Fehlermeldung statt stillem Abbruch.
- 19.11., 12 Uhr: campaigns.poll-Absturz behoben (Vyro-Status „active“), dadurch kam Vyro-Treffer #313 „GTA VI YouTube Livestream“ nie an. Gescheiterte Redaktions-Jobs schließen den Kandidaten ab („kein Material“) statt ihn hängen zu lassen; 38 hängende Kandidaten neu eingestellt, 14 Bobby-Kandidaten (Abo-VOD) abgeschlossen. 2h-Bericht zeigt „📦 Bereit zum Posten“ mit Clip, Plattform und Uhrzeit. Neue IShowSpeed-Kampagnen werden mit 🚨 gemeldet. 165 Tests grün.
- 19.11.: VOD-Backfill für Twitch (vergangene GTA-6-Streams der Kampagnen-Streamer, Zuschauer-Clips als Signal); Puffer-Lücken aus dem VOD.
- 19.11.: KI-Verbot der Kampagnen kein Ausschluss mehr (Andy); Gate-Stopps sofort in Telegram, Hindernisse im 2h-Bericht.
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
- 140 Tests grün.

- Zernio live geprüft (18.11.): TikTok EN und Instagram EN verbunden und übernommen; TikTok-Probelauf „Account can publish now“ (öffentlich möglich, kein Business-Nachweis nötig). Instagram per Instagram-Login → Partnerschafts-Label aus.
- Logo und Banner unter `assets/branding/` (Banner zusätzlich 2560×1440 für YouTube).
- 18.11. nachts: Twitch verbunden (dave_thompson96). Kampagne-14-Footage (IShowSpeed, 2:53 h) läuft durch die Pipeline; neuer Transkript-Scan liefert die Kandidaten, Schwelle für Kampagnen testweise 60.
- 30 weitere Outreach-Entwürfe im Projektpostfach (große deutsche Kanäle), DM-Vorlagen (`docs/OUTREACH_VORLAGEN.md`), Vorschlag zum Lockern der Regeln (`docs/VORSCHLAG_REGELN.md`).
- Bild-Karussell „Noch 1 Tag“ DE und EN in Telegram zur Freigabe.
- 18.11., 14:30: Werbe-Label nicht mehr im Bild (nur Caption bzw. TikTok-Schalter). Tomo (Kampagne 124): Einreichen nicht möglich, Posts laufen ohne Einreichungs-Aufforderung weiter.
- 18.11., 14 Uhr: Claude-Limit 6 $ (5,50 €), Chefredakteur nur ab Vorfilter 60 (~40 % günstiger), bis 250 Aufrufe/Tag. Telegram zeigt jeden Post als „✅ GEPOSTET auf …“. Neu zugeschnittene Clips (Luffy, Tomo #1) neu gepostet; **alte Posts muss Andy in den Apps löschen** (Zernio kann das bei IG/TikTok nicht).
- 18.11., 13 Uhr: **Erste echte Posts**: EN-Karussell und Clip 1 (Kampagne 14) auf TikTok EN und Instagram EN. **Maximaler Output** (Andy): 30 Posts/Tag je Konto (TikTok 15, Schnittstellen-Grenze), 3 min Abstand (Schwelle wieder 70/60); Erinnerung zur Neubewertung am 02.12. per Telegram. Hochformat: Streamer oben, Bildschirm unten ohne doppeltes Gesicht (von Andy abgenommen).
- 18.11. mittags: **Themenradar** (täglich 16 Uhr): drei Post-Ideen aus Twitch-Daten (Live-Zuschauer, größte Streams, Top-Clips) mit Knopf „Bauen“ → Karussell zur Freigabe. Erster Lauf: 2,47 Mio. Zuschauer in der GTA-VI-Kategorie. Reddit: AnythingMCP kann nur Reddit Ads, Daten-API nur auf Antrag (`docs/REDDIT_API_ANLEITUNG.md`).
- 18.11. mittags: **Kampagne 124 (Tomo, YouTube)** aktiv; Andy hat die YouTube-Ausnahme für Tomos Streams freigegeben. Livestream wird in 15-Minuten-Stücken aufgenommen (`scripts/youtube_live.py`) und läuft durch den Eingang. DE-Launch-Karussell hat Andy selbst auf Instagram DE und TikTok DE gepostet.
- 18.11. mittags: **Regeln gelockert** (Punkte 1–6): öffentliche Clip-Erlaubnis aus Twitch-Beschreibungen → Entwurf → Knopf; dritte Kampagnen-Börse Vyro, auch Gaming-Kampagnen ohne GTA; Kampagnen-Clips automatisch nach 10 Freigaben in Folge (Knopf „Nicht posten“); Anlauf 5 Posts/Tag, danach TikTok 12, YouTube 8, Instagram 4; TikTok-Werbehinweis über den Plattform-Schalter. TikTok-Karussells mit Titel aus der Commercial Music Library. 7 Outreach-Mails per Gmail-Connector gesendet. Reddit: kein Zugriff in dieser Sitzung (Connector fehlt, Seite gesperrt). 146 Tests grün.
- 18.11. morgens: **Echtes Posten an** (Andys Freigabe). Heute: EN-Karussell 13:09, Clip 1 13:40/13:45, Clip 2 14:15/14:20 auf TikTok EN und Instagram EN (Abstand jetzt 30 min). DE-Karussell übersprungen (kein DE-Konto). 140 Tests grün.

## Nicht geprüft
- Erster echter Post über Zernio (heute 13:09 Karussell, ab 14:40 Clips).
- Offizieller Twitch-Weg live (braucht `./clips twitch connect` und einen Streamer mit Editor-Rolle).
- Mitschnitt mit echtem Stream (erst mit aktiver Kampagnen-Erlaubnis für einen Twitch/Kick-Streamer).
- Ende-zu-Ende an einem echten GTA-6-Moment (ab Release).

## Nächster Schritt
- Mi: Zernio + Konten verbinden → `./clips accounts sync` → Ende-zu-Ende-Test im Testbetrieb (YouTube privat, TikTok Entwurf).
- Danach Andys Freigabe für echtes Posten (`publish.live: true`).
- Nach dem Launch: übersetzte Varianten, M10 Analytics und Lernschleife, streamclipping.ai.

## Blocker / Wartet auf Andy
- Reddit als Quelle: Zugang zur Reddit-Daten-API müsste Andy beantragen (AnythingMCP hat nur Reddit Ads; Testphase endet 25.11.).
- **Zernio: DE-Konten (TikTok, Instagram) und beide YouTube-Kanäle nachverbinden** (je 6 $/Monat) – ohne DE-Konten keine Clips deutscher Streamer.
- Instagram EN: Anzeigename „GTA VI Clips“ → „Leonida Clips“ (Markenrecht); nach Facebook-Freischaltung über Facebook Login neu verbinden.
- **Content Rewards: Clip-Links binnen 30 Minuten nach dem Posten einreichen** (Telegram erinnert, heute ab ca. 13:45 und 14:20).
- Regel-Vorschlag besprechen (`docs/VORSCHLAG_REGELN.md`).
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
