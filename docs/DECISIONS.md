# Entscheidungen und Abweichungen

Format: Datum · Thema · Entscheidung/Befund · Quelle · Folge für den Code.
Weicht die offizielle Doku von der Recherche (`01_KONZEPT.md`, Handoff Abschnitt 11) ab, gilt die Doku.

---

## Offene Entscheidungen D1–D7 (Stand 16.11.2026)

| # | Thema | Voreinstellung (gilt ohne Antwort) | Antwort Andy |
|---|---|---|---|
| D1 | Laufort | Linux-Server, Docker Compose | **Lokal auf dem Mac** (16.11.) |
| D2 | streamlink-Mitschnitt für Kampagnen | Nein (`ingest.allow_recorder: false`) | **Ja, für Kampagnen-Streams** (16.11., Andy: „bitte schalte streamlink-mitschnitt für kampagnen streams frei“) **und für Streamer mit schriftlicher Zusage** (17.11., Andy: „Ja, mit Zusage“). `allow_recorder: true`; `rights.check` erlaubt `recorder` nur bei Erlaubnissen der Art `campaign`, `direct_written`, `direct_oauth` (nicht `public_statement`), die ihn in `ingest_modes` führen. **18.11.:** auch `public_statement` (öffentliche Clip-Erlaubnis, von Andy per Knopf bestätigt; Andy: Regel-Vorschläge „nach deiner Empfehlung direkt umsetzen“). Ein Mitschnitt-Platz bleibt für direkte Zusagen reserviert. Risiko (Sperre von Twitch-Account/Heim-IP) ist Andy bekannt. |
| D3 | Accounts (Handles, Plattform, Sprache, mit Zernio verbunden?) | 6 Accounts: EN/DE × TikTok/YouTube/Instagram | 6 Accounts, Andy legt sie nach `docs/EINRICHTUNG.md` an |
| D4 | Posting-Dienst Zernio | Ja | **Ja** |
| D5 | Freigabe-Modus per Telegram | Ja, bis < 5 % Ablehnungen über 50 Clips | **Ja** |
| D6 | Tageslimit API-Kosten | 3 € | **3 €**, Erhöhung möglich, wenn bessere Ergebnisse es rechtfertigen |
| D7 | Transkription | Groq `whisper-large-v3-turbo` | **Groq** |

Befund zum lokalen Rechner (16.11.): macOS 27, Apple Silicon, 8 Kerne, 8 GB RAM, Docker und uv vorhanden, ffmpeg per Homebrew nachinstalliert, streamlink fehlt. Freier Speicher nach Aufräumen: 48 GB.

### Folgen aus D1 (lokal auf dem Mac)
- Ringpuffer verkleinert: `buffer_hours: 2`, `max_parallel: 3` → ca. 18 GB statt 55 GB. Plattenwächter wie geplant (unter 15 % frei aufräumen, unter 8 % Pause).
- **Betrieb nativ statt Docker (16.11.):** Auf dem Mac läuft die Pipeline direkt mit `./clips run`, Autostart und Neustart nach Absturz über launchd (wird vor dem Go-live in Block 4 eingerichtet). Gründe: Apples Hardware-Videoencoder (`h264_videotoolbox`, in ffmpeg-full vorhanden) ist nur nativ nutzbar und rendert deutlich schneller; keine Linux-VM, die 1–2 GB der 8 GB RAM belegt; ffmpeg mit libass ist schon installiert. Dockerfile und Compose bleiben im Repo für einen späteren Umzug auf einen Server. Colima ist per Homebrew vorhanden und wäre der Ausweichweg für Docker auf dem Mac (kein Docker Desktop nötig).
- Der Mac darf nicht schlafen: Netzteil, „Ruhezustand verhindern“; launchd startet den Prozess bei Absturz neu.
- Kein öffentlicher HTTPS-Endpunkt → Kick-Chat-Webhooks erst später (z. B. über einen Tunnel). Kick im MVP nur Discovery + Audio.
- OAuth-Rückleitungen laufen über `http://localhost:8765/...`.

### Bewertung Open-Source-Projekt Q25 (R3LAMP4GO/clipping-gta-6), 16.11.
- Python, AGPL-3.0, 46 Commits, 2 Sterne. Auswahl von Moment, Hook und Layout trifft ein Agent (Claude Code/Codex) im Dialog, nicht deterministischer Code. Kein Rechte-Gate.
- **Entscheidung: nur als Ideenquelle, kein Code übernommen** (vermeidet AGPL-Pflichten und passt nicht zur fail-closed-Architektur).
- Übernommene Ideen: Signale pro Sekunde als eigene Spalten speichern (erklärbare Kandidaten); Mitschnitt in festen Blöcken plus Healthcheck „live, aber nimmt nicht auf“; Ledger bereits genutzter Quellbereiche gegen Duplikate; deterministische Prüfungen vor dem Rendern, die blockieren statt nur zu warnen.

### Umsetzungsentscheidungen M0/M1 (16.11.)
- Kostenbremse: ab Tageslimit nur noch Vorfilter (Haiku); ab dem 1,5-Fachen (4,50 €) gar keine Modellaufrufe mehr. Opus-Modelle lehnt der Kostenzähler ab. Kurs USD→EUR 0,92 als Annahme in `config.yaml`.
- Notbremse `/stop` lässt sich nur über den Knopf „Notbremse lösen“ bzw. `clips resume --release-stop` lösen; `/resume` allein hebt nur `/pause` auf.
- Streamer-Status `blocked` aus dem Seed = „keine Freigabe bekannt“ und wird durch eine bestätigte Erlaubnis zu `allowed`. Harte Sperre (Löschaufforderung) läuft über die Tabelle `blocklist` (`clips rights block`) und widerruft alle Erlaubnisse; Bestätigen ist dann gesperrt.
- Bei mehreren passenden Erlaubnissen gewinnt: Kampagne vor direct_oauth vor direct_written vor public_statement (Kampagne bringt Geld und erzwingt Kennzeichnung).
- Kampagnen-Erlaubnisse erzwingen `disclosure_required = 1`; eine Kampagne ohne Kennzeichnung wird schon beim Anlegen abgelehnt.
- `rights.check` prüft zusätzlich den globalen Schalter `ingest.allow_recorder` und verbietet YouTube-Quellen außer `local_file` (R5).
- Ergänzungen am Schema: `streamers.notes`, `permissions.created_at`, Tabellen `flags` (persistente Schalter) und `costs`; CHECK „Nachweis Pflicht“ auch in der DB.
- Lokal braucht der Renderer `/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg` (das normale Homebrew-ffmpeg hat kein libass); im Container das Debian-ffmpeg.
- Seed-Logins mit „ungeprüft“ in den Notizen sind geraten; Discovery löst sie in Block 2 gegen die Plattform auf.

### M2 Kampagnen-Monitor (16.11.)
- Content Rewards: die öffentliche Seite `/campaigns` enthält die erste Seite (ca. 26, „trending“) als eingebettete Daten. Weitere Seiten laden nur über `/api/` (robots.txt: gesperrt) → wir lesen nur die erste Seite. Neue GTA-Kampagnen dürften dort in der Launch-Woche auftauchen; zusätzlich Discords (Andy).
- clyper.io: Verzeichnis je Creator mit Gruppe now/ended/none. Erster Abruf = eine Sammelmeldung, danach nur Wechsel auf „now“.
- Treffer: Stichworte `gta`, `gta 6`, `gta vi`, `grand theft auto` (Wortgrenzen) oder Name eines Streamers aus dem Register.
- Abruf alle 30 min, eigener User-Agent ohne persönliche Daten, eine kaputte Quelle stoppt die anderen nicht; die nächste Runde wird vor dem Abruf eingeplant.
- Geführter Dialog im Terminal (`clips campaigns join <id>`) statt in Telegram (schneller gebaut, gleiche Wirkung). Bestätigen der Erlaubnis setzt die Kampagne auf `active`; erschöpfte Kampagnen (Budget ≤ 1 $ oder 100 %) gehen auf `exhausted` → `rights.check` verbietet sofort.
- streamclipping.ai: noch nicht eingebunden.

### M3 Discovery (17.11.)
- Twitch-Spiel-ID „Grand Theft Auto VI“: `1867279146` (live geprüft). Register-Streamer werden direkt per `user_login` abgefragt (bis 100), Clips nur aus GTA-VI-Streams (`discovery.gta_only`).
- Kick: `/public/v2/livestreams` mit Kategorie-IDs aus `/public/v2/categories?name=`; Register-Abgleich über den Kanal-Slug.
- Priorität = Zuschauer × (1 + Satz je 1.000 Views bei Kampagnen, sonst 1) × Frische (1 / (1 + Stunden/12)). Offizieller Ingest wird vor Mitschnitt bevorzugt, wenn beide erlaubt sind.
- Meldungen: „LIVE + erlaubt“ einmal je Stream; Hinweis bei `watch`-Streamern, die GTA 6 ohne aktive Erlaubnis streamen.
- Outreach: deutsche Kanäle (Twitch + Kick) mit 300–5.000 Zuschauern, nicht im Register; tägliche CSV um 10 Uhr nach `data/outreach/` plus Telegram-Zusammenfassung. Versand bleibt manuell.

### M4 Ingest (17.11.)
- **Deutsche Streamer haben Vorrang (Andy, 17.11.: „vor allem zusätzlich auch deutsche Streamer clippen“).** Weg dafür: Der Streamer trägt Andys Twitch-Account als **Editor** ein (ein Klick im Creator-Dashboard). Andy verbindet seinen Account einmal per OAuth (`clips twitch connect`, Rückleitung localhost:8765). Damit gehen „Create Clip From VOD“ und „Get Clips Download“ (inkl. Hochformat) für alle Kanäle, bei denen er Editor ist. Eine Streamer-seitige App-Autorisierung bräuchte eine öffentliche Rückleitungsadresse und entfällt im MVP. Das Anschreiben bittet jetzt ausdrücklich um die Editor-Rolle.
- Offizielle Clips sind max. 60 s; ohne gespeicherte VODs nur „Create Clip“ live (letzte Sekunden). Erzeugte Clips erscheinen öffentlich im Kanal des Streamers.
- Kick-Streamer mit direkter Zustimmung: kein offizieller Clip-Weg → im MVP nicht clipbar, solange D2 auf Kampagnen beschränkt ist.
- Mitschnitt: `streamlink --stdout … | ffmpeg -f segment` mit 60-s-Segmenten, Dateiname = Startzeit (UTC); Twitch-Werbung filtert streamlink selbst. Abgleich alle 30 s mit der Watchlist, erneute Rechteprüfung vor jedem Start, Neustart mit Wartezeit nach Abstürzen, Stopp sobald die Erlaubnis wegfällt.
- Ausschneiden bildgenau über Segmentgrenzen (Neu-Kodierung), Lücken > 5 s → kein Clip.
- Plattenwächter alle 5 min: Ringpuffer 2 h, unter 15 % frei älteste Segmente löschen (jüngste 10 min bleiben), unter 8 % Mitschnitt pausieren + Telegram, Clips nach 14 Tagen löschen.
- OAuth-Tokens verschlüsselt (Fernet) in `data/tokens/`, Schlüssel daneben; beides gitignored und für Claude gesperrt.

### M5–M11 (17.11.)
- **Signale:** Twitch-Chat anonym über IRC (nur Zählungen, keine Texte gespeichert), Chat 7 s zurückverschoben (Stream-Verzögerung + Reaktionszeit), Lautheit je Sekunde (EBU R128, momentan) aus fertigen Segmenten, Zuschauer-Clips über Get Clips (Moment = VOD-Offset bzw. Erstellzeit − Anteil der Dauer). z-Werte mit Mindeststreuung, damit ruhige Phasen keine Scheinspitzen erzeugen. Kandidat = [Spitze − 30 s, Spitze + 15 s], frühestens 90 s nach dem Moment.
- **Redaktion:** Strukturausgabe per `output_config.format` (kein erzwungenes `tool_choice`, kein `temperature`); Haiku `effort: low`, Sonnet `effort: medium`. Ohne Transkript entfällt der Vorfilter, der Chefredakteur bekommt den Hinweis „Risiken im Zweifel hoch“. Offizielle Twitch-Clips werden erst für Kandidaten erzeugt (erscheinen öffentlich im Kanal des Streamers).
- **Übersetzte Varianten** (EN-Untertitel für DE-Streamer usw.) sind noch nicht gebaut; gerendert wird die Originalsprache. Folgt nach dem Launch, nur mit `translation_allowed`.
- **Renderer:** drei Layouts; Chatfenster (per Sonnet erkannt) wird immer herausgeschnitten; Stile/Hook-Position je Clip zufällig, aber reproduzierbar (Seed = Kandidat).
- **Gate:** 11 Prüfungen (Schritt 3 des Handoffs ist in „format“ und „required_fields“ geteilt). Musikrisiko 0,3–0,5 → Prüfung durch Andy. Hassrede-Wortliste bewusst kurz, Redaktion bewertet zusätzlich.
- **Freigabe:** Clips kommen als Video in Telegram (max. 50 MB). `/auto` und `/review` schalten den Modus; der Wechsel auf Automatik bleibt Andys Entscheidung (D5: < 5 % Ablehnung über 50 Clips).
- **Publisher:** Geplant wird lokal, gesendet mit `publishNow` – so hält `/stop` jeden noch nicht gesendeten Post. Idempotenzschlüssel = UUID5(Clip, Konto). Ruhezeiten: DE 1–7 Uhr, EN 6–13 Uhr (Berliner Zeit = US-Nacht). Bezahlte Clips: „Werbung |“/„Ad |“ in Titel und Beschreibung, TikTok `commercial_content_type: brand_content`, Instagram `isPaidPartnership` (nur mit Facebook Login), YouTube ohne Feld → nur Bild + Text.
- **Testbetrieb `publish.live: false`** (CLAUDE.md: kein Posten auf echten Konten ohne Andys Freigabe): YouTube privat, TikTok als Entwurf ins Creator-Postfach, Instagram übersprungen. Umschalten auf `true` erst nach ausdrücklicher Freigabe durch Andy.
- **Betrieb:** Startskript `./clips` (uv war im Terminal nicht im PATH). Autostart per launchd-Agent `com.andy.gta6clips` (`./clips service install`), Log-Rotation 10 MB × 5, tägliches DB-Backup 4 Uhr (7 Stück).

### Kampagnen automatisch auslesen (17.11., Andys Wunsch)
- Statt Fragebogen: Detailseite lesen (Content Rewards liefert Name, Beschreibung, Satz/Min/Max je Plattform, Budget, Anzahl versteckter Regeln strukturiert) → Sonnet überträgt das Briefing ins feste Format → Entwurf mit Nachweis-Snapshot (`data/evidence/campaign-<id>-….json`) → Andy aktiviert per Knopf (R1 bleibt: Bestätigung durch Andy).
- Fragen nur bei echten Lücken (max. 3); Antworten/Zusatzregeln per Telegram-Text oder Screenshot, dann neu auslesen. Alte Entwürfe werden dabei widerrufen und ersetzt.
- Keine Anmeldung bei Content Rewards durch die Pipeline (R2): Was erst nach dem Beitritt sichtbar ist, schickt Andy.
- Kampagnen mit bereitgestelltem Material: Eingangsordner `data/inbox/kampagne-<id>/`, Verarbeitung erst nach Aktivierung, Highlights nur aus dem Ton (kein Chat).
- Release-Regel (kein Material vor dem 19.11.) gilt nur für GTA-6-Inhalte, nicht für Kampagnen-Footage anderer Inhalte.
- Outreach vor dem Release zusätzlich mit deutschen GTA-V-Streamern (Twitch/Kick), weil in der GTA-VI-Kategorie noch kaum Deutsche streamen.

### Zusagen und Outreach (17.11.)
- Mitschnitt hat Vorrang vor dem offiziellen Twitch-Weg, wenn beides erlaubt ist (Ton-Signal, lückenloser Puffer, keine öffentlichen Clips im Streamer-Kanal). Die Editor-Rolle ist damit nur noch ein Angebot im Anschreiben, keine Bedingung.
- Zusage eintragen per Telegram: Screenshot mit Bildunterschrift „zusage twitch:<kanal>“ → Sonnet prüft, ob es eine klare Zustimmung ist, und liest Einschränkungen (Plattformen, Übersetzung, Zusammenschnitte) → Entwurf mit Screenshot als Nachweis → Andy tippt „Aktivieren“. Keine klare Zustimmung → nichts angelegt.
- **Kein automatischer Versand von Anfragen** (Andy fragte am 17.11. danach): harte Regel R2 (keine Massen-DMs), Plattformen sperren dafür Konten, unverlangte Werbe-Mails sind nach § 7 UWG unzulässig. Stattdessen: fertige persönliche Nachricht je Kanal (Haiku schreibt den ersten Satz aus dem Stream-Titel, nichts Erfundenes), Kontakt-Hinweis, als Telegram-Karte mit Codeblock (Antippen kopiert) und Knopf „Angeschrieben“. Kleinere Kanäle zuerst (antworten eher).

### Kontakte nachschlagen und Mail-Entwürfe (17.11.)
- Kontakte nur aus öffentlich angegebenen Profilangaben (Twitch „Über mich“), einzeln im Browser für die Tagesliste, kein automatisiertes Scraping in der Pipeline. Bevorzugt Geschäfts-/Management-Adressen.
- Mails werden nur als **Gmail-Entwürfe** angelegt; Andy sendet selbst (R2, § 7 UWG, Versand in seinem Namen). Kontaktliste liegt lokal in `data/outreach/kontakte-<datum>.csv` (gitignored); nach 30 Tagen ohne Antwort löschen (DSGVO, Datensparsamkeit).
- Englische Vorlage für EN-Streamer ergänzt (Kanal „Leonida Clips“).
- Projekt-Postfach ist **leonidas.clips96@gmail.com** (Chrome `/u/1`). Die ersten 16 Entwürfe landeten versehentlich im privaten Konto (`/u/0` öffnet immer das erste angemeldete Konto); sie wurden dort gelöscht und im Projektkonto neu angelegt. Vor jeder Gmail-Aktion Kontotitel prüfen.

### Zernio live (18.11.)
- `GET /v1/accounts` liefert `_id`, `platform`, `username`, `displayName`, `isActive`, `profileId` (teils als Objekt), `permissions`. Sprache wird aus dem Handle abgeleitet (`.en`/`.de`), sonst aus dem Profilnamen.
- Jede neue TikTok-Verbindung läuft über Zernios „TikTok for Business“-App: Videos nur `PUBLIC_TO_EVERYONE` oder `draft: true`. Kein verifiziertes TikTok-Business-Konto nötig; Probelauf (`dryRun`) für TikTok EN: „Account can publish now“.
- Instagram EN ist per Instagram-Login verbunden (Scopes `instagram_business_*`). `isPaidPartnership` nur bei Konten mit `paid_label_ok` (nach Facebook-Login-Verbindung per CLI setzen), sonst würde Instagram den Post ablehnen; R3 bleibt über Bild + „Ad |“ erfüllt.
- Abfrage der TikTok-Sichtbarkeitsstufen ist optional (Fehler → PUBLIC_TO_EVERYONE).

### Ausnahme YouTube-Download Kampagne 14 (18.11.)
- Andy (18.11.): „Hiermit erlaube ich dir dich über die projektregeln in diesem spezifischen Punkt hinwegzusetzen und den YouTube Inhalt herunterzuladen“.
- Umfang: **einmalig** das Video `youtube.com/live/Kyv61l2vF6M` (IShowSpeed, Stream 6.11.2026, 2:53:11) **komplett**, max. 1080p, als Material für Kampagne 14 (Expedia × IShowSpeed). Andy (18.11.): Das verlinkte Video ist genau der erlaubte Teil; die Briefing-Angabe „ab 2:56:29“ bezieht sich auf den Gesamtstream und ist hier nicht maßgeblich.
- Andy wurde vorher auf das Risiko hingewiesen (YouTube-Nutzungsbedingungen, § 95a UrhG). Die Pipeline lädt weiterhin nie selbst von YouTube (`ingest.allow_youtube_download: false`, R5 unverändert); der Download erfolgt von Hand außerhalb der Pipeline.

### Footage-Kandidaten und Redaktion (18.11., nachts)
- Kampagne 14: Die Lautheit allein lieferte aus 2:53 h nur 5 Spitzen (Schwelle 1,5); mit Schwelle 1,0 (nur Footage) 30 Kandidaten – alle abgelehnt (Gerede statt Highlights; IShowSpeed ist durchgehend laut).
- Neu: **Transkript-Scan** für Footage (`inbox.transcript_scan`, `./clips ingest scan <id>`). Video in 10-Minuten-Stücken über Groq transkribieren, Haiku markiert bis 5 Momente je Stück (Score ≥ 60), Fenster ±25 s um den Moment. Kosten für 2:53 h: 0,11 € (Groq) + < 0,01 € (Haiku). Läuft automatisch für neue Dateien im Footage-Ordner.
- YouTube „Meistgesehen“-Kurve und Live-Chat-Mitschnitt geprüft: für Kyv61l2vF6M nicht vorhanden.
- Redaktion: Vorfilter bekommt das Kampagnen-Briefing; Sponsor (Expedia) muss nicht im Clip vorkommen; Mitspieler/Gäste allein sind kein Drittpersonen-Risiko; zu lange Begründung wird gekürzt statt verworfen; Hashtags ohne #gta6-Zwang bei Nicht-GTA-Inhalt.
- **Schwelle für Kampagnen-Footage testweise 60 statt 70** (`editor.campaign_min_score`), weil im Review-Modus Andy jeden Clip selbst freigibt. Zurückdrehen in `config/config.yaml`, falls die Clips zu schwach sind.
- Tagesgrenze Chefredakteur 60 → 100 Aufrufe: Mit Footage-Nachläufen waren die 60 am 18.11. um 1:30 Uhr verbraucht (1,06 €). Bremse bleibt das 3-€-Budget (D6).

### Twitch verbunden (18.11.)
- `./clips twitch connect`: Konto **dave_thompson96** (Scopes clips:edit, editor:manage:clips, channel:manage:clips). Streamer tragen dieses Konto als Editor ein.

### Outreach-Runde 2 (18.11.)
- 30 weitere Gmail-Entwürfe im Projektpostfach (leonidas.clips96), nur große und GTA-nahe deutsche Kanäle, Adressen aus Twitch-Infoseiten bzw. Impressum (PietSmiet, Bonjwa). Liste: `data/outreach/kontakte-2026-11-18.csv`.
- Text ohne Social-Handles (Profile noch leer), Absender „Andy, Leonida Clips“, Angebot von Beispiel-Clips. Agenturadressen → „Team von …“, private Adressen → Du-Form.
- Panne beim ersten Entwurf: Das Schreibfenster öffnete sich nicht, der Text ging als Tastenkürzel an Gmail und öffnete zehnmal die Hilfeseite „Abo kündigen“ (nur Seiten geöffnet, nichts abgeschickt; Papierkorb/Spam/Posteingang geprüft, unverändert). Seitdem: Schreibfenster per Klick, vor jedem Tippen Fokus per Skript prüfen.

### Bild-Karussell (18.11.)
- Kanalvorstellung „Noch 1 Tag“ als nahtloses Panorama (5 × 1080×1350), flache Vektorgrafik mit Filmkorn statt generiertem Bild, gerendert mit Headless-Chrome (`./clips carousel make`). DE und EN, Caption mit Hashtags und Fan-Hinweis.
- Freigabe per Telegram-Knopf (`approve:carousel:<id>`), Änderungen im Chat. Posten erst nach Andys Live-Freigabe.
- Zernio-Doku (llms.txt, docs.zernio.com/posts/create-post, Stand Sept. 2026): Bilder als mehrere `mediaItems` mit `type: "image"` (JPEG/PNG). Instagram-Karussell bis 20 Bilder; TikTok-Fotokarussell bis 35 Bilder (`mediaType: "photo"`, `privacy_level` aus creator_info, `content_preview_confirmed`, `express_consent_given`, optional `auto_add_music`, `photoCoverIndex`), Foto-Posts dürfen öffentlich sein, Titel max. 90 Zeichen; YouTube nur mit Video. Offen: Instagram-Seitenverhältnis/Größe und Bild-Presign – beim ersten echten Post mit `dryRun` prüfen.

### Echtes Posten an (18.11., morgens)
- Andy (18.11.): „Du kannst jetzt echt das Posten aktivieren.“ → `publish.live: true`. Englische Posts nur auf englische Konten, deutsche nur auf deutsche (Konto-Auswahl nach Plattform **und** Sprache; ohne passendes Konto wird übersprungen).
- Verbunden sind nur TikTok EN und Instagram EN. YouTube und alle DE-Konten fehlen → DE-Karussell übersprungen, YouTube-Ziele übersprungen.
- Andy hat beide Kampagne-14-Clips freigegeben. Die Clips sind 1080×1920 (9:16); in Telegram wirkten sie quadratisch, weil der Bot keine Maße mitschickte → jetzt mit Breite, Höhe, Länge und Vorschaubild.
- Erster Tag: EN-Karussell 13:09, Clip 1 14:40/14:45, Clip 2 16:10/16:15 (Mindestabstand 90 min je Konto; Karussell zählt nicht im Takt der Pipeline, Zeiten einmalig von Hand gesetzt).
- Karussell-Posting: Instagram-Karussell und TikTok-Fotopost über Zernio. Probelauf TikTok: „Account can publish now“; Instagram kennt keinen Zernio-Probelauf.
- Tests erzwingen jetzt den Testbetrieb (`conftest.py`), unabhängig von `config.yaml`.

### Takt, Musik, Posting-Anbieter (18.11., vormittags)
- Andy: Mindestabstand zwischen zwei Posts auf demselben Konto **30 statt 90 Minuten** (Zufallsversatz 10 statt 20 min). Heutige Zeiten: Karussell 13:09, Clip 1 13:40/13:45, Clip 2 14:15/14:20. Der eigentliche Begrenzer ist jetzt der Anlauf (7 Tage höchstens 3 Posts pro Konto und Tag).
- Musik bei Bild-Posts: TikTok-Fotoposts nur mit `auto_add_music` (TikTok wählt einen empfohlenen Song, nur bei Direktpost; einen bestimmten Titel kann die offizielle Schnittstelle nicht setzen, der Song lässt sich danach in der App ändern). Instagram-Karussells können per API keine Musik bekommen; lizenzierte Audios gibt es per API nur für Reels und nur bei Verbindung über Facebook Login. Eigene Musik in die Dateien zu mischen bleibt verboten (R4, keine Lizenzmusik). Offizielle GTA-Songs sind kommerzielle Titel; TikTok-Business-Konten sehen nur die Commercial Music Library.
  Quellen: developers.tiktok.com/doc/content-posting-api-reference-photo-post, developers.facebook.com (IG User Media), changelog.zernio.com (auto music für TikTok-Bildposts).
- Posting-Anbieter verglichen (Preise laut Anbieterseiten/Vergleichen, Stand Okt./Nov. 2026, nicht live getestet): Zernio 2 Konten frei, Konto 3–10 je 6 $/Monat (6 Konten = 24 $). Post for Me 10 $/Monat für 1.000 Posts, unbegrenzt Konten, kein Gratisplan (TikTok-Direktpost unbestätigt). Upload-Post Basic 16–24 $/Monat, unbegrenzt Posts, ein Profil verbindet je Plattform ein Konto (Gratisplan ohne TikTok). bundle.social: unbegrenzt Konten auf Bezahlplänen, Preise widersprüchlich. Entscheidung: in der Launch-Woche bei Zernio bleiben (geprüft und eingebaut); Wechsel lohnt erst bei deutlich mehr Konten.

### Regeln gelockert (18.11., mittags)
Andy: „setze alle vorgeschlagenen regeländerungen nach deiner empfehlung direkt um“ → Punkte 1–6 aus `docs/VORSCHLAG_REGELN.md`, Punkt 7 (Posten ohne Zusage) nicht.
- **1 Öffentliche Clip-Erlaubnis:** Alle 30 min werden live GTA-Kanäle auf Twitch (DE/EN, ab 50 Zuschauern) über Helix „Get Users“ (`description`) auf Sätze wie „Clips erlaubt“ / „feel free to clip“ geprüft; jeder Kanal höchstens einmal pro Woche (`policy_checks`). Jede Einschränkung („nur mit Absprache“, „keine Reuploads“, „ask before“) verwirft die Stelle. Fund → Erlaubnis-Entwurf `public_statement` (Nachweis: JSON mit Text, Quelle, Zeit) → Telegram „Übernehmen/Verwerfen“; aktiv erst nach Andys Knopf. Bestätigt zählt sie wie eine Zusage, auch für den Mitschnitt (D2 erweitert). Plattform-Grenzen („nicht auf YouTube“, „nur TikTok“) werden übernommen, Credit immer. Panels liefert die Twitch-API nicht; headless Chrome lädt sie nicht zuverlässig → Panel-Funde per CLI mit Screenshot. Kick noch nicht.
- **2 Mehr Kampagnen:** dritte Börse **Vyro** (vyro.com/campaigns, Beast Industries; robots.txt erlaubt alles außer /admin, Stand 18.11.). Gemeldet werden jetzt auch Gaming-/Streamer-Kampagnen ohne GTA („Gaming ohne GTA“), Andy entscheidet per Knopf. Kampagnen ohne Restbudget werden nicht gemeldet. Weitere Börsen (clipping.net: Vercel-Sperre; reach.cat, elev8or) nicht angebunden.
- **3 Auto-Modus Kampagnen:** Kampagnen-Clips gehen nach bestandenem Gate automatisch raus, sobald die letzten 10 Entscheidungen über Kampagnen-Clips Freigaben waren (`gate.campaign_auto_after`). Andy bekommt jeden Clip trotzdem mit Knopf „Nicht posten“ (sagt geplante Posts ab, zählt als Ablehnung → Automatik pausiert bis zu 10 neuen Freigaben). Zusagen von Streamern bleiben im Freigabe-Modus.
- **4 Mehr Posts:** Anlauf 5 statt 3 Posts pro Konto und Tag, nach 7 Tagen TikTok 12, YouTube 8, Instagram 4 (`pacing.max_per_day` je Plattform). Abstand 30 min bleibt.
- **5 Schwelle 60 für Kampagnen:** läuft weiter als Test.
- **6 Kennzeichnung über Plattform-Schalter:** TikTok (live) `commercialContentType: "brand_content"` → kein „Werbung |“/„Ad |“ mehr im Text. Instagram nur mit Facebook-Login-Verbindung (`paid_label_ok`), sonst Text. YouTube: Zernio hat kein Feld → Text bleibt. Der Hinweis „Werbung/Ad“ im Bild bleibt überall. Quelle: docs.zernio.com/platforms/tiktok/fields (Feldnamen snake_case oder camelCase, Stand 18.11.2026), …/instagram/fields (`isPaidPartnership` nur mit `loginMethod=facebook_login`).

### Musik für TikTok-Karussells (18.11.)
- Zernio unterstützt bei Konten über die TikTok-for-Business-App einen bestimmten Titel aus der **Commercial Music Library** (`tiktokSettings.musicSoundInfo.musicSoundId`, Liste: `GET /v1/accounts/{id}/tiktok/commercial-music`, 100 Trend-Titel je Land, keine Suche). Live geprüft: unser TikTok EN ist eine Business-App-Verbindung, Liste kommt.
- Auswahl: beliebtester Titel mit GTA-passendem Genre (Hip-Hop/Rap, Elektro, Latin, Phonk …), mit Ausschnitt-ID (`clip.id`; die Voll-Titel-ID zeigte in Deutschland „nicht verfügbar“), Geräusche (Genre „ALL“) ausgeschlossen. Sonst `auto_add_music`. Offizielle GTA-Songs sind nicht in der Bibliothek. Plattform-lizenzierte Musik ist keine „Lizenzmusik“ im Sinne von R4 (wir mischen nichts in die Dateien).
- Quelle: docs.zernio.com/platforms/tiktok/locations-music, docs.zernio.com/accounts/list-tiktok-commercial-music

### Outreach per Gmail-Connector (18.11.)
- Andy: Anschreiben aus den Telegram-Vorschlägen direkt im Projektpostfach (leonidas.clips96) schreiben und ohne Prüfung senden. Der Connector ist das Projektkonto (geprüft). Versand einzeln und persönlich, Format wie die 46 Mails vom Morgen; Adressen nur aus der Twitch-Info des Kanals (angemeldet in Andys Chrome sichtbar, im eingebauten Browser nicht). Kanäle ohne Adresse bleiben bei DM. Kein automatischer Versand durch die Pipeline (R2, keine Massen-DMs).
- 18.11.: 7 Mails gesendet (Hector, jussef, Chriddel, Kalle, xbabyrhi, donxcarlitoo, xNikGo); kalle@1fluss.de unzustellbar → an info@1fluss.com aus derselben Twitch-Info. 9 Kanäle ohne Adresse.

### Reddit (18.11.)
- AnythingMCP-Connector (Andys Workspace, angemeldet als u/leonida_clips) ist verbunden, enthält aber nur **Reddit Ads API v3** (Werbekonten, Kampagnen, Berichte). Im AnythingMCP-Katalog gibt es keinen Connector, der Subreddits/Beiträge liest. Testphase endet 25.11.
- Reddit-Daten-API: seit Nov. 2025 keine Selbstbedienung mehr, Zugang nur auf Antrag (Responsible Builder Policy), kommerzielle Nutzung nur mit Vertrag (laut Reddit-Ankündigung in r/redditdev und Sekundärquellen; Reddits eigene Policy-Seite nicht direkt gelesen). Anonyme Abrufe (`.json`) beantwortet Reddit mit 403; reddit.com ist in beiden Browsern gesperrt. Umgehen (fremde Kennung, Scraping) machen wir nicht.
- Rechtlich: Beiträge gehören den Nutzern; Clips/Bilder anderer nur mit Zusage des Urhebers. Nicht gebaut: automatisches Repost und Massen-DMs.
- Folge: Reddit bleibt außen vor, bis Andy Zugang beantragt und bekommt; dann als zweite Quelle für den Themenradar.

### Themenradar (18.11.)
- Andy: „baue den Themenradar ein“. Quellen (offizielle Twitch-API, vorhandene Zugangsdaten): Helix „Get Streams“ für die GTA-Kategorie (gerade live: Zuschauer gesamt, Kanäle, größte Streams gesamt und deutsch) und „Get Clips“ (meistgesehene Clips der letzten 24 h, DE/EN, ab 200 Aufrufen, ohne Spoiler-/Story-/Leak-Wörter). Vor dem Release zusätzlich GTA V.
- Erster Lauf (Top-8-Clip-Titel als Karussell) war laut Andy inhaltlich sinnlos („carmen: DRIVERMELLA“). Neu: täglich 16 Uhr **drei Post-Ideen**, die für sich allein Sinn ergeben (Zahlen, Ranglisten mit Zuschauern, Community-Fragen); Telegram zeigt je Idee eine Vorschau mit Knopf „Bauen“, erst dann wird gerendert (`radar_ideas`, Job `radar.build`) und das Karussell kommt zur Freigabe. Sofort: `./clips carousel radar`.
- Rechte: nur Text (Name, Zahlen, sinngemäßer Moment) auf eigener Grafik, kein Footage.

### YouTube-Ausnahme Kampagne 124 (18.11.)
- Kampagne 124 „TOMO GTA VI Clipping“ (Content Rewards, 2 $/1.000 Aufrufe, 1.000 $ Budget, EN): Tomo streamt auf YouTube. Andy (AskUserQuestion): „Ja, alle Tomo-Streams“ – Ausnahme von „kein YouTube-Download“ für Tomos Streams/Videos, solange die Kampagne aktiv ist. Eingetragen in `ingest.youtube_campaign_exceptions` und CLAUDE.md.
- Weg: `scripts/youtube_live.py` (prüft vor jedem Stück Ausnahme-Liste und Kampagnenstatus) nimmt den Livestream mit streamlink in 15-Minuten-Stücken (1080p60, ca. 530 MB je Stück) auf und legt fertige Stücke in `data/inbox/kampagne-124/`; ab dort Eingang wie Kampagne 14 (Transkript-Scan, Redaktion, Gate, Freigabe).
- streamlink springt bei YouTube nicht an den Streamanfang zurück (`--hls-live-restart` brachte Segment 1733 statt 0); das Nachladen der ersten Stunde per yt-dlp hat die Sicherheitsprüfung von Claude Code blockiert (Programm hätte erst geladen werden müssen) → erste Stunde fehlt.

### Maximaler Output zum Start (18.11., mittags)
- Andy: „Post-Limit pro Tag auf 30 Clips, Zeit zwischen den Clips 3 min … Quantität vor Qualität … in 2 Wochen erinnern … Zeiten für den englischen und deutschen Account einhalten.“
- Umgesetzt: kein Anlauf mehr, 30 Posts je Konto und Tag (Instagram, YouTube), **TikTok 15** – mehr Videos lässt die Schnittstelle nicht zu (Zernio: 15 Videos + 15 Fotoposts je Konto in rollierenden 24 h bei Business-App-Konten; darüber hält Zernio Posts zurück, TikTok hat zusätzlich ein eigenes Limit). Instagram: 100 Posts/24 h. Zernio: 25 Posts/Stunde je Konto (3 min = 20/h). Abstand 3 min, Streuung 1 min. Ruhezeiten DE 1–7, EN 6–13 Uhr bleiben.
- Passend zu „Quantität vor Qualität“ kurz Redaktions-Schwelle 70 → 60 / 60 → 50; am Nachmittag auf Andys Wunsch zurück auf **70 (eigene) / 60 (Kampagnen)**.
- Geplante Posts sofort vorgezogen (13:13–13:20). Erinnerung per Telegram am 02.12.2026, 10 Uhr (Job `reminder.telegram`).
- Quelle: docs.zernio.com/platforms/tiktok/posts („Daily posting caps“), docs.zernio.com/guides/rate-limits, docs.zernio.com/platforms/instagram.
- Fix: Die Redaktion schrieb „Ad |“ selbst in die Beschreibung (Prompt-Anweisung) → entfernt; der Code streicht ein solches Präfix und kennzeichnet je Plattform.

### Hochformat-Zuschnitt (18.11., nachmittags)
- Andy (Screenshot vom Reel): „der Clip passt vom Zuschnitt gar nicht … achte drauf, dass im Hochformat alles Wichtige gut zu sehen ist.“
- Ursachen: (1) Die Facecam-Erkennung lief einmal je Streamer und galt 30 min; der Luffy-Clip (Shop-Bildschirm mit Kamera-Einblendung) bekam so die Erkennung des Kamera-Clips davor („Kamera füllt das Bild“) → harter Mittelausschnitt auf leere Fläche. (2) Im geteilten Layout sparte der Gameplay-Teil nur den Chat aus, nicht die Kamera → Tomos Gesicht doppelt.
- Neu: Erkennung je Szene (Stream + 5-Minuten-Fenster) auf dem Mittelbild des Clips. Andy: „Streamer und Bildschirm gleichzeitig gut sehen“ → mit Kamera-Einblendung **immer** geteiltes Bild (Vorschlag der Redaktion zählt nicht): oben Kamera, unten Bildschirm formatfüllend aus dem Bereich links/rechts/ober-/unterhalb der Kamera, ohne Chat. Andy hat diese Fassung (Luffy-Clip und Tomo-Clip 5 neu) als **Standard** abgenommen; eine Variante mit verkleinertem Bildschirm und unscharfem Rand ist verworfen. Kamera füllt das Bild → Hochkant-Ausschnitt aufs Gesicht zentriert. Keine Kamera → ganzes Bild auf unscharfem Hintergrund; kein zufälliger Mittelausschnitt mehr.
- Clip 5 (noch nicht gepostet) neu gerendert. Geposteten Clips 2 (Luffy) und 3 (Tomo) bleiben vorerst online; Löschen und neu posten nur mit Andys Zusage.

### Kosten, Effizienz, Post-Hinweis (18.11., nachmittags)
- Andy: Claude-Limit „von 3 $ auf 6 $“ → `costs.daily_limit_eur: 5.5` (≈ 6 $ bei 0,92). Chefredakteur bis 250 Aufrufe/Tag (vorher 100; das Limit war um 14 Uhr erreicht, 7 Tomo-Kandidaten lagen deshalb und sind neu eingereiht).
- Effizienz: 85 % der Kosten sind Chefredakteur-Aufrufe (Sonnet, ~0,019 $ je Kandidat). Am 18.11. kam kein Kandidat mit Vorfilter-Schätzung < 60 durch (alle 6 durchgekommenen: 62–82), 39 von ~94 Sonnet-Aufrufen lagen darunter → `editor.prefilter_min_score: 60` (Kandidat endet beim Vorfilter, ~40 % weniger Sonnet-Kosten).
- Telegram: jeder Post kommt mit „✅ GEPOSTET auf <Plattform> <Sprache> (@Konto)“, Clip-Nummer, Streamer, Hook und Link; bei Kampagnen im selben Text die Einreichungsfrist. Fehler als „❌ NICHT GEPOSTET“.
- Neuschnitte: Zernio kann Posts auf Instagram und TikTok nicht löschen („Unpublish … Not supported on Instagram, TikTok“, docs.zernio.com/posts/unpublish-post). Neu zugeschnittene Fassungen als eigene Clips (#7 Luffy, #8 Tomo) gepostet; die alten Posts löscht Andy in den Apps.
- Aufnahme-Skript lief mit altem Programmstand und stoppte bei der neuen Einstellung (fail-closed) → neu gestartet, wenige Sekunden verloren.

### Werbe-Label nur noch in der Caption; Tomo ohne Einreichung (18.11., nachmittags)
- Andy: „bitte entferne das Ad-Label in den Videos, in der Caption reicht die Markierung.“ → kein „Werbung/Ad“ mehr im Bild (Renderer), die Gate-Prüfung „Werbekennzeichnung im Bild“ entfällt. Bezahlte Clips bleiben gekennzeichnet (R3): Instagram und YouTube mit „Werbung |“/„Ad |“ am Anfang von Titel und Caption, TikTok mit dem Plattform-Schalter „Bezahlte Partnerschaft“ (`commercialContentType: brand_content`).
- Andy: „Für Tomo kann ich aktuell nicht mehr einreichen, aber wir posten trotzdem weiter.“ → `campaigns.submissions_open = 0` für Kampagne 124 (`./clips campaigns submissions 124 --closed`): Posts laufen weiter, Telegram zeigt nur „✅ GEPOSTET … Einreichen gerade nicht möglich“, keine Frist und keine Erinnerung. Offene Tomo-Einreichungen auf `not_possible`. Kampagne bleibt aktiv (Erlaubnis und YouTube-Ausnahme gelten weiter).

### Kampagne 127 Dasgasd3m × RUCKUS (18.11.)
- Andy beigetreten; Regeln aus dem Briefing (von Andy in den Chat kopiert): Streamer Dom = **kick:dasgasd3m**; nur sein GTA-6-Stream vom **19.11.2026** (live oder VOD), keine älteren Clips; Kampagne öffnet 19.11., 9:00 PST (18:00 Uhr bei uns), Einreichen bis 19.12.; nur TikTok und YouTube Shorts; Credit „dasgasd3m on Kick“, Link kick.com/dasgasd3m, **#dasgasdom3**; bezahlt kennzeichnen; Einreichen binnen 30 min.
- Umgesetzt: Erlaubnis #5 (campaign, Mitschnitt, Ziele tiktok/youtube, EN), Aufnahmefenster 19.11. 08:00 UTC bis 20.11. 12:00 UTC, Pflicht-Hashtag, Credit, Beschreibungszeile, Briefing für die Redaktion. Neu: Posts warten bis `campaigns.starts_at` (19.11., 17:00 UTC).
- Doms Stream am 18.11. zählt nicht → Mitschnitt gestoppt (Rechte-Gate, Aufnahmefenster).

### Nur noch GTA-6-Gameplay (18.11., nachmittags)
- Andy: „wir fokussieren uns wirklich nur auf GTA 6 Gameplay … die Kampagne ohne GTA erstmal ignorieren, bei IShowSpeed nichts weiter posten.“
- Kampagnen 14 (IShowSpeed) und 128 (TJR) auf `joined` (nicht aktiv → Rechte-Gate sperrt Ingest/Render/Post; per Telegram „Aktivieren“ wieder einschaltbar). Keine Meldungen mehr für Gaming-Kampagnen ohne GTA. Vorfilter und Chefredakteur verlangen auch bei Kampagnen GTA-6-Spielszenen (Just Chatting, IRL, andere Spiele → raus). Outreach/Radar ohne GTA V.
- Kampagne 129 Clix (Pool 5.000 $, min. 400.000 Aufrufe je Video, #Clix, Name „Clix“ in Caption, keine Logos/KI/Negativdarstellung, Material ab 18.11.) aktiv, Mitschnitt läuft; Kampagne 124 (Tomo) und 127 (Dom, ab 19.11.) bleiben.

### Release-Zeit und Live-Transkript-Scan (18.11., abends)
- Gate verwarf alle Live-Kandidaten als „Aufnahme vor dem Release“ (release_at 19.11. 0 Uhr MEZ), obwohl GTA 6 ab 19.11. 0 Uhr Neuseeland offiziell läuft (Clix, Dom streamen seit Mittag in der GTA-VI-Kategorie). → `release_at: 2026-11-18T12:00+01:00`. Kein Leak-Material: offizielles Gameplay nach dem frühesten Start.
- Clix brachte über Chat/Lautstärke kaum Kandidaten (6 in ~75 min). Neu: Job `live.transcript_scan` alle 10 min für jeden laufenden Mitschnitt (Groq + Haiku wie bei Footage, bis 5 Kandidaten je Fenster, höchstens 30 min zurück), Stand in `live_scans`. Kosten < 1 Cent je 10 min.

### Werbehinweis nicht als erstes Wort (18.11., abends)
- Andy: „Ad“ nicht als erstes Wort, weil es dann in der Suche/Vorschau vorne steht. → Instagram/YouTube: „#ad“ bzw. „#Werbung“ am Ende der **ersten Zeile** der Beschreibung und am Ende des Titels, Titel so gekürzt, dass der Hinweis in den ersten 60 Zeichen bleibt (sichtbarer Bereich). TikTok weiter über den Plattform-Schalter. Rechtlich bleibt der Hinweis in der sichtbaren Vorschau; ganz ans Ende (hinter „mehr“) wäre nach UWG/MStV und den Kampagnenregeln („where viewers will notice“) zu versteckt.
- Alle 6 Zernio-Konten verbunden (EN: TikTok/Instagram leonida.clips.en, YouTube leonida.clips.96; DE: TikTok leonida.clip.de, Instagram leonida.clips.de, YouTube leonida.clips.96_de). Tomo-Clips 5, 6, 8, 9 auf YouTube EN nachgeholt; IShowSpeed-Clips nicht (Kampagne pausiert).

### Ssemble, Kommentar-Antworten (18.11., abends)
- Vierte Börse **Ssemble Clip Rewards** (ssemble.com/clip-rewards, `liveCampaigns` in den Next.js-Daten; robots.txt erlaubt alles außer /api/ und /register). Eigene Ssemble-Kampagnen als Quelle `ssemble`, gespiegelte Whop-/Content-Rewards-Kampagnen unter `content_rewards` (gleiche ID, keine Doppelten). Bringt CR-Kampagnen, die nicht auf deren erster Seite stehen (z. B. LACY GTA VI Pool 12.500 $, BOBBY VAN RIPER GTA VI). Keine deutsche Kampagnen-Börse gefunden.
- **Kommentar-Antworten** (Andy: Kommentare automatisch beantworten): Job `comments.reply` alle 10 min über die Zernio-Inbox, Haiku formuliert (Prompt `prompts/comment_reply.md`), max. 20 je Lauf / 150 je Tag, Telegram „💬 Kommentar beantwortet …“. Übersprungen: eigene Konten, schon beantwortete, Spam/Hass/Beleidigung/Streit. Kosten ~0,03 Cent je Antwort (Haiku, API – nicht über Andys Claude-Abo, die Pipeline läuft unabhängig vom Chat).
- **Nicht gebaut:** Liken/Kommentieren fremder Videos zur Reichweitensteigerung – automatisierte Interaktion verstößt gegen die Regeln von TikTok/Instagram/YouTube und gegen die Kampagnenregeln („manipulated engagement … one strike and you're out“).
- Duldung ohne Zusage: keine belastbaren Quellen (Foren/Blogs widersprüchlich, Clip-Funktion ≠ Repost-Erlaubnis). Weiter nur Kampagnen, Zusagen und öffentlich erklärte Erlaubnis (public_statement, Andy bestätigt).

### Kampagne 205 JShock (18.11., abends)
- Reach-Kampagne, Pool 3.000 $: JShock = **twitch:jshock9nine** (die automatisch angelegte Erlaubnis zeigte auf den falschen Kanal „jshock“ → korrigiert). Nur aktuelle Streams (ab 18.11.), TikTok/Reels/Shorts, EN, #JShock, keine Logos außer dem **Pflicht-Wasserzeichen „jshock9nine“** (`assets/campaigns/jshock9nine-watermark.png`, `campaigns.watermark_path`; der Renderer legt es unten mittig über App-Leiste/unter Untertiteln ein), keine Negativdarstellung, keine KI, keine japanischen Texte. Einreichen binnen 30 min. Fokus bleibt GTA-6-Gameplay.

### Lacy- und Clix-Kampagnen (18.11., abends)
- Regeln von Andy im Chat gespeichert: 220 „Lacy 30 Day“ (Pool 25–30k $, alle aktuellen Lacy-Inhalte, #Lacy), 162 „LACY GTA VI Marathon“ (Pool 12.500 $, nur Marathon ab 18.11., #LACY), 189 „Clix Pool“ (#Clix, ab 2026, Auszahlung ab 500.000 Aufrufen). Alle: Name in Caption, Streamer als Hauptfigur, keine Logos, keine Negativdarstellung, EN-Publikum, Einreichen binnen 30 min.
- Ein Post darf nur bei einer Kampagne eingereicht werden; bei mehreren gleichrangigen Erlaubnissen gewinnt die älteste. Aktiv genutzt: **Lacy → 220** (von Andy aktiviert), **Clix → 129** (niedrigere Schwelle 400.000 statt 500.000). 162 und 189 bleiben gespeichert, aber inaktiv; doppelte Entwürfe von 162 widerrufen.
- Lacy (≈19.000 Zuschauer) und Clix werden live mitgeschnitten; X ist nicht verbunden.

### Captions und Titelbild (18.11., abends)
- Andy: mehr Emojis, mehr Engagement. Chefredakteur schreibt Captions jetzt als Aufhänger mit 2–3 passenden Emojis, kurzem Kontext und einer konkreten Frage an die Zuschauer (Kommentare); Titel mit 1 Emoji, wichtige Wörter in den ersten 50 Zeichen; 5 Hashtags (breit + Nische, keine #fyp/#viral). Ehrlichkeit bleibt Pflicht (kein Clickbait, kein falscher Kontext – Kampagnenregeln).
- Titelbild = stärkster Moment (Spitze des Kandidaten) statt erstes Bild: TikTok `video_cover_timestamp_ms`, Instagram `thumbOffset`.
- Kampagne 303 YourRAGE GTA 6 Pool (5.000 $, twitch:yourragegaming) von Andy gefunden, als Entwurf vorbereitet; die Content-Rewards-Quelle liest nur die erste (Trend-)Seite, daher verpasst.

### Vorfilter mit Stream-Kategorie, Kampagnen-Gruppen (18.11., abends)
- Vorfilter verwarf fast alles mit „kein GTA-6-Element im Transkript“ (sieht keine Bilder). Neu: er bekommt die Twitch/Kick-Kategorie; „Grand Theft Auto VI“ gilt als GTA-6-Gameplay, auch ohne Nennung im Text. Verworfen nur noch klar Nicht-Spiel (Pause, Giveaway, Just Chatting über anderes) oder anderes Spiel. Bildprüfung bleibt beim Chefredakteur.
- Content Rewards zeigt öffentlich nur eine Seite (Sortier-/Seitenparameter wirkungslos). Neu: Detailseiten der GTA-Kampagnen und der beigetretenen werden gelesen (max. 6 je Lauf), ihre `group.campaignIds` liefern verwandte Kampagnen (max. 10 neue Detailseiten je Lauf).

### Posten ohne Einreichung, YouTube automatisch, Speicher (18.11., abends)
- Andy: Für jede beigetretene Kampagne posten, auch wenn Einreichen nicht möglich ist („solange ich Clips machen darf“). Tomo war schon so eingestellt (`submissions_open = 0`); kam nichts, weil seine YouTube-Aufnahme nur von Hand startete.
- Andy: „automatisiere das konstant für alle Streamer“ → Job `ingest.youtube_watch` alle 5 min: prüft youtube.com/@<kanal>/live für die YouTube-Streamer aller aktiven Kampagnen (`ingest.youtube_all_campaigns: true`) und startet `scripts/youtube_live.py`. Ohne Kampagne bleibt YouTube tabu. Twitch/Kick liefen schon automatisch.
- Speicher: IShowSpeed-Rohmaterial (5,4 GB) auf Andys Wunsch gelöscht. Zwischendateien entschiedener Kandidaten räumt die Speicherprüfung jetzt selbst weg. Fertige Clips gehen nach 14 Tagen nach iCloud Drive („GTA6 Clips Archiv“, `storage.archive_dir`) und werden lokal per `brctl evict` freigegeben (iCloud-Plan mit genug Platz nötig).
- 2-Stunden-Statusbericht in Telegram (nur Datenbank, keine KI-Kosten).

---

## Prüfliste V1–V12 (verifiziert 16.11.2026)

### V1 Zernio – bestätigt mit Ergänzungen
- `POST /v1/posts`; Medien vorher über `POST /v1/media/presign` hochladen, dann öffentliche HTTPS-URL in `mediaItems`. Header `Idempotency-Key` (UUID, 24 h) wird unterstützt → nutzen für (Clip, Konto).
- Ohne `publishNow`/`scheduledFor`/Queue wird ein Post nur **Entwurf**. `requiresApproval` existiert (Freigabe per `POST /v1/posts/{id}/review`), wir nutzen aber unsere eigene Telegram-Freigabe.
- TikTok: `platformSpecificData.privacyLevel` muss aus der Creator-Info-API stammen; Konten über die **TikTok-for-Business-App** posten immer öffentlich. Kennzeichnung über `commercialContentType` (`brand_content` | `brand_organic` | none); Branded Content nicht mit `SELF_ONLY`. `dryRun` (nur TikTok) für Vorabprüfung. Video 3 s – 10 min, ≤ 4 GB.
- YouTube: kein Shorts-Schalter, Shorts werden über Länge und Seitenverhältnis erkannt. `platformSpecificData.visibility`, `madeForKids`, `title`. **Kein Feld für bezahlte Produktplatzierung dokumentiert** → R3 nur über Bild + Text; bezahlte YouTube-Clips gehen laut Handoff in `review`.
- Instagram: nur Business/Creator; 100 Posts/24 h (Limit per Endpunkt abfragen, nicht hart codieren); Reels ≤ 15 min, ≤ 300 MB. Paid-Partnership-Label **nur bei Verbindung über Facebook Login** → beim Verbinden der IG-Konten in Zernio Facebook Login wählen.
- Preise unverändert: 2 Konten gratis, Konto 3–10 je 6 $/Monat, Posts unbegrenzt, API und Analytics auch im Gratis-Tarif. Snapchat ist bei Zernio „Closed beta“.
- Offen: genaue Feldnamen für Reels und Paid Partnership (Unterseite „Posts, Stories & Reels“) – vor M9 nachlesen.
- Quellen: docs.zernio.com/posts/create-post, /platforms/tiktok, /platforms/youtube, /platforms/instagram, zernio.com/pricing

### V2 TikTok – bestätigt
- Unauditierte Clients posten nur `SELF_ONLY`; max. 5 Nutzer/24 h. Tageslimit je Konto „typischerweise ca. 15 Posts“, geteilt über alle Clients. Unser Pacing (max. 8/Tag) liegt darunter.
- Quelle: developers.tiktok.com/doc/content-sharing-guidelines

### V3 Twitch Helix – bestätigt, eine Abweichung
- `GET /helix/clips` (App-Token reicht, keine Scopes; genau einer von `broadcaster_id`/`game_id`/`id`; `started_at`/`ended_at`; max. ca. 1.000 Ergebnisse per Paginierung).
- `POST /helix/clips` (Create Clip, live): **Scope `clips:edit`** (nicht `channel:manage:clips`), Dauer 5–60 s, asynchron, 60 s auf Ergebnis warten.
- `POST /helix/videos/clips` (Clip from VOD): `editor:manage:clips` oder `channel:manage:clips`; Pflicht `editor_id`, `broadcaster_id`, `vod_id`, `vod_offset` (= **Ende** des Clips), `title`; Dauer 5–60 s.
- `GET /helix/clips/downloads`: `editor:manage:clips` oder `channel:manage:clips`, `editor_id` + `broadcaster_id` + 1–10 `clip_id`, 100 Anfragen/min. Liefert `landscape_download_url` **und `portrait_download_url`** (beide können null sein, URLs temporär).
- Kein Endpunkt als Beta markiert.
- Folge: Offizielle Clips sind max. 60 s → passt zu `hard_len_s: [8, 60]`. Hochformat-URL nutzen, wenn vorhanden; sonst eigenes Layout.
- Quelle: dev.twitch.tv/docs/api/reference/clips

### V4 Kick – Abweichung
- Basis `https://api.kick.com`. **`GET /public/v1/livestreams` ist veraltet → `GET /public/v2/livestreams`** (`category_id[]` max. 25, `language_code[]`, `limit` 1–1000, `cursor`). App-Token per Client Credentials (`https://id.kick.com/oauth/token`) reicht.
- Chat lesend offiziell nur als **Webhook-Event `chat.message.sent`** (`POST /public/v1/events/subscriptions`, mit App-Token und `broadcaster_user_id`); unverifizierte Apps max. 1.000 Abos für dieses Event. Braucht einen öffentlich erreichbaren HTTPS-Endpunkt.
- Kein offizieller Clips-Endpunkt → Kick-Zuschauer-Clips nicht nutzen (wie geplant).
- Folge: Kick-Chat erst, wenn ein öffentlicher Webhook-Endpunkt existiert (abhängig von D1); im MVP Kick nur Discovery + Audio-Signal.
- Quellen: docs.kick.com/apis/livestreams, docs.kick.com/events/subscribe-to-events

### V5 YouTube Data API – Abweichung, Entscheidung bleibt
- Die aktuelle Doku zu `videos.insert` sagt jetzt, dass Uploads aus unverifizierten Projekten **nicht** mehr auf privat beschränkt sind; 100 Aufrufe/Tag.
- Entscheidung: trotzdem über Zernio posten (ein Adapter für alle Plattformen, keine eigenen OAuth-Flows). Eigener YouTube-Upload bleibt als Rückfallebene möglich.
- Quelle: developers.google.com/youtube/v3/docs/videos/insert

### V6 Whop/Content Rewards – nicht belegt → manueller Weg
- Whop-Bounties: `POST /bounty_submissions` mit `bounty_id` + `deliverable.urls`, nur mit Nutzer-Credential. Kein Bezug zu Content Rewards dokumentiert.
- Content-Rewards-Bedingungen: keine Creator-API, kein Feed; Einreichung binnen 30 Minuten (Ziff. 7.12); Bots/gekaufte Views → Dauerausschluss.
- Entscheidung: Einreichung per Telegram (Link + Restzeit + Knopf „Eingereicht“). `WHOP_USER_TOKEN` bleibt ungenutzt. Erneut prüfen, falls Content Rewards eine API veröffentlicht.
- Quellen: docs.whop.com/developer/bounties/run-a-bounty-program.md, contentrewards.com/terms

### V7 Kampagnen-Quellen – schonendes Abrufen erlaubt
- contentrewards.com/robots.txt: Crawlen allgemein erlaubt, gesperrt u. a. `/api/`, `/dev/`, Onboarding-/Konto-Seiten. Bedingungen verbieten Scraping nicht ausdrücklich.
- clyper.io/robots.txt: `/clipping-programs` erlaubt; gesperrt `/app/`, `/api/`.
- streamclipping.ai: nicht geprüft → vor Einbau prüfen.
- Entscheidung: öffentliche HTML-Seiten alle 30 min, eigener User-Agent mit Kontakt, Cache/ETag, keine `/api/`-Pfade, kein Login. Kein Apify im MVP.

### V8 Instagram – bestätigt, Detail
- 100 API-Posts/24 h (Abschnitt Karussell nennt widersprüchlich 50 → nur Limit-Endpunkt zählt). `media_type=REELS`. `is_paid_partnership` existiert, **nur „Instagram API with Facebook Login“**.
- Quelle: developers.facebook.com/documentation/instagram-platform/content-publishing

### V9 Claude – Preise bestätigt, API-Abweichung
- `claude-haiku-5-5` 0,10/0,50 $ je Mio. Tokens (bis 100.000 Prompt-Tokens, darüber 0,50/2,50 $); `claude-sonnet-5-5` 2/10 $; `claude-opus-5-5` 4/20 $.
- **Abweichung:** Erzwungene Tool-Wahl (`tool_choice` `any`/`tool`) liefert bei Sonnet 5.5 einen 400-Fehler. Strukturierte Ausgabe stattdessen über `output_config.format` (JSON-Schema) bzw. `tool_choice: auto` + `strict: true`; zusätzlich pydantic-Validierung wie geplant.
- `temperature`/`top_p`/`top_k` seit 21.10.2026 nicht mehr senden.
- Sonnet 5.5: Denken lässt sich nicht mit `disabled` abschalten; für den Chefredakteur `effort` niedrig ansetzen (Kosten). Haiku 5.5 Standard-`effort` ist `medium`.
- Quelle: Anthropic-Modelltabelle (claude-api-Skill, Stand 06.10.2026)

### V10 Groq Whisper – bestätigt mit Detail
- `whisper-large-v3-turbo` 0,04 $/h (nur Transkription, keine Übersetzung). Dateigröße 25 MB (Free) / 100 MB (Dev-Tier), größere über `url`. Wortzeiten über `timestamp_granularities[]=word` mit `response_format=verbose_json`. **Mindestabrechnung 10 s je Anfrage.**
- Folge: Kandidatenfenster (ca. 45 s) als einzelne Anfragen sind unkritisch.
- Quelle: console.groq.com/docs/speech-to-text

### V11 YouTube Spielgewalt – bestätigt, Shorts weiter offen
- Startbild oder erste 7 s → keine Werbeeinnahmen; Startbild oder Sekunde 8–15 → eingeschränkt; danach normal. Shorts werden nicht erwähnt → Regel gilt bei uns trotzdem (R4).
- Quelle: support.google.com/youtube/answer/10291745

### V12 Längen/Sicherheitszonen – teilweise
- YouTube Shorts bis 3 min (offizielle Hilfeseite 15424877, Text nicht direkt lesbar; mehrere Sekundärquellen). TikTok über Zernio 3 s – 10 min. Reels über API bis 15 min. Unser Ziel 18–45 s, hart 8–60 s liegt überall innerhalb.
- Sicherheitszonen: keine offiziellen Zahlen gefunden → Startwerte aus M7 bleiben Annahme, nach ersten Posts visuell prüfen.
- Spotlight: nicht MVP, nicht geprüft.

## 19.11.2026 – KI-Verbot der Kampagnen kein Ausschluss mehr; Hindernisse laufend melden
- Abweichung vom Handoff (Abschnitt Gate, Punkt 10): Kampagnen mit `ai_content_forbidden` werden mitgepostet.
  Begründung: Das Verbot meint komplett KI-erzeugte Videos; unsere Clips sind echtes Stream-Material, KI hilft nur
  bei Auswahl, Untertiteln und Hook. Entscheidung Andy, 19.11. Restrisiko: Strike bei strenger Auslegung.
- Gate-Stopps gehen sofort als „🚧“-Meldung in Telegram; der 2-Stunden-Bericht listet Hindernisse (abgebrochene
  Jobs, Gate-Gründe, Budget, fehlgeschlagene Posts, hängende Kandidaten, endende Kampagnen, fehlende Erlaubnis).

## 19.11.2026 – Vergangene GTA-6-Streams nachholen (VOD-Backfill)
- Andy: standardmäßig alle GTA-6-Streams der Kampagnen-Streamer clippen, auch die vor dem Beitritt.
- Weg: Twitch-VODs (offizielle Helix-API) der Streamer mit bestätigter Kampagnen-Erlaubnis in aktiven Kampagnen,
  alle 3 h, höchstens 14 Tage zurück und nie vor dem Release. Signal sind die Zuschauer-Clips mit GTA-6-Kategorie
  und VOD-Position; geladen wird per streamlink nur das Fenster des Moments, nicht das ganze VOD.
- Rechte unverändert fail-closed: Footage-Fenster der Erlaubnis und Release-Regel prüft die Redaktion je Moment.
- Nebeneffekt: Fehlt ein Moment im 2-h-Puffer (Neustart), holt die Pipeline ihn aus dem Twitch-VOD.
- Nicht abgedeckt: Kick (keine offizielle VOD-Liste) und YouTube-VODs.

## 19.11.2026 – Hängende Kandidaten und IShowSpeed-Alarm
- Stirbt ein Redaktions-Job endgültig (5 Versuche), wird der Kandidat abgeschlossen: `rejected_media` bei MediaMissing, sonst `failed` (`jobs.ON_DEAD`). Vorher blieb er ewig „new“ und tauchte als „hängt in der Warteschlange“ auf.
- IShowSpeed: kein Mitschnitt seines YouTube-Livestreams, weil keine Erlaubnis dafür besteht. Kampagne 14 deckt nur den Stream vom 06.11. und verbietet andere Streams. Stattdessen meldet der Kampagnen-Monitor neue Speed-Kampagnen hervorgehoben (`monitor.WATCH`), Andy prüft, ob sie Livestreams erlauben.

## 19.11.2026 – Erste direkte Zusage (Marvin, marv_livee)
- Zusage per Instagram-DM, Screenshot als Nachweis. Eingetragen als `direct_written`, DE, TikTok/YouTube/Instagram, Ingest official+recorder, Credit „twitch.tv/marv_livee“, Verbot negative_portrayal. Seine Bedingung „keine Long-Form“ ist durch Kurzclips erfüllt (Zusammenschnitte aus). Andy hat die Aktivierung in der Session verlangt.
- VOD-Backfill gilt auch für schriftliche Zusagen, nicht nur für Kampagnen.

## 19.11.2026 – Kampagne 313 nur mit frame.io-Material
- Andy: Für Kampagne 313 ausschließlich den frame.io-Ordner der Kampagne nutzen, keinen Mitschnitt des YouTube-Streams. Erlaubnis #20 (local_file, TikTok/IG, EN, #launchdayonYT, Werbung).
- Kein Download über die interne frame.io-GraphQL-Schnittstelle (Sicherheitsprüfung hat das abgelehnt). Andy lädt über „Alle herunterladen“ und legt die MP4s in `data/inbox/kampagne-313/`; der Eingang übernimmt automatisch.

## 19.11.2026 – Instagram statt Mail; kurze Footage-Dateien
- Andy: Instagram-DMs wirken bei deutschen Streamern besser als Mails. Alle Mail-Kontakte ohne Antwort bekommen eine DM-Karte (Profil-Link + Text) in Telegram; Andy schreibt selbst (keine automatischen DMs).
- Footage-Dateien bis 3 Minuten (vorgeschnittene Replays) gehen als ein Kandidat über die ganze Datei an die Redaktion; Fenster enden nie hinter dem Dateiende.

## 19.11.2026 – Claude-Limit 10 € für drei Tage
- Andy: Tageslimit für die nächsten drei Tage 10 €. Umgesetzt als befristete Erhöhung bis einschließlich 21.11. (Ortszeit), danach greift wieder `daily_limit_eur` 5,50 € ohne Handgriff. Die Obergrenze der Chefredakteur-Aufrufe skaliert im gleichen Verhältnis.

## 20.11.2026 – Mehr Output: Schwellen 60/50, zwei Job-Spuren
- Andy: „Qualitätsstufe einen Ticken runter, mehr Output“. Chefredakteur-Schwelle 70 → 60 (eigene Streams), 60 → 50 (Kampagnen), Vorfilter 45 → 40. Freigabe in Telegram bleibt.
- Rückwirkend nur Kandidaten seit Release, deren Absage laut Begründung allein an der alten Schwelle lag (keine Cutscene/Spoiler/fehlendes Gameplay); Nachprüfung im Code, ohne neue KI-Aufrufe.
- Job-Runner: schwere Jobs (Redaktion, Rendern) laufen in einer eigenen Spur, alles andere parallel; jeder Job hat 30 min Zeitlimit, damit ein hängender Job (z. B. nach dem Ruhezustand) nichts mehr blockiert.

## 20.11.2026 – Sieben Instagram-Zusagen, deutscher Kanal
- Andy hat die Zusagen als Screenshots in der Session geschickt und die Aufnahme verlangt. Eingetragen wie Marvin: direct_written, DE, alle drei Plattformen, Ingest official+recorder, Verbot negative_portrayal. Wer keine Editor-Rolle gibt (Mitra, Floyd), wird per Mitschnitt geclippt; das deckt die Zusage („Clips gehen ja auch ohne“).
- MØSSI: „immer verlinken“ ist über den Pflicht-Credit (Kanalname im Bild, Link in der Beschreibung) erfüllt.

## 20.11.2026 – Bildprüfung mit Haiku, Budget-Warnstufen
- Andy: erst Bildprüfung einbauen, dann das Budget heute um 8 € erhöhen. Haiku sieht dieselben sechs Standbilder wie Sonnet und lehnt nur klar Unpassendes ab (Menü, Ladebildschirm, IRL, nur Facecam, Cutscene, anderes Spiel); im Zweifel geht der Kandidat weiter an Sonnet. Kosten etwa 0,03 Cent statt 1,8 Cent je Kandidat.
- Zuschlag als `costs.extra_eur` je Datum, damit er um Mitternacht von selbst entfällt.
- Telegram-Warnungen gestuft (50/75/90/100 %, dazu 150 % = auch Vorfilter aus), mit Hochrechnung, wann das Budget leer ist. Die alte Einzelmeldung beim Erreichen des Limits entfällt.

## 21.11.2026 – Zusage per Sprachnachricht
- Mari und Jens haben per Instagram-Sprachnachricht zugesagt. Den Inhalt kann die Pipeline nicht prüfen; als Beleg gilt der Screenshot plus Andys ausdrückliche Bestätigung in der Session („Zusage“). Eingetragen wie die übrigen DM-Zusagen.
