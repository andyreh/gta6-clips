# Handoff an Claude Code (Opus 5.5): GTA-6-Clip-Pipeline bauen

Du (Opus) übernimmst die Umsetzung. Der Auftraggeber ist Andy (Deutschland, Einzelperson, Budget 200 € für Setup + Monat 1). Recherche und Konzept stehen in `01_KONZEPT.md` – **lies sie zuerst vollständig**; dort steht das Warum hinter jeder Entscheidung, mit Quellen. Dieses Dokument ist die Bauanleitung.

Heute ist Montag, 16.11.2026. GTA 6 erscheint Donnerstag, 19.11.2026, 00:00 Uhr deutscher Zeit. Ziel: lauffähiges MVP bis Mittwochabend.

---

## 0. So arbeitest du

1. Lies `01_KONZEPT.md` und dieses Dokument ganz.
2. Stelle Andy die offenen Entscheidungen aus Abschnitt 2 in **einer** Nachricht. Ohne Antwort gelten die Voreinstellungen.
3. Arbeite die Prüfliste in Abschnitt 11 ab (Fakten, die sich seit der Recherche geändert haben können). Nutze offizielle Doku. Weicht etwas ab, gilt die Doku; notiere die Abweichung in `docs/DECISIONS.md`.
4. Baue in der Reihenfolge aus Abschnitt 9. Nach jedem Meilenstein: Tests grün, kurzer Stand an Andy (3 Zeilen), weiter.
5. Wenn Zeit knapp wird: Der kritische Pfad ist M0 → M1 → M4 (lokale Datei + offizieller Weg) → M5 (nur Audio + Zuschauer-Clips) → M6 → M7 → M8 → M9 im Freigabe-Modus. Alles andere kann nach dem Launch folgen.
6. Halte Kosten klein: Haiku 5.5 für Vorfilter und Übersetzung, Sonnet 5.5 für die Redaktionsentscheidung mit Bildern. Kein Opus im laufenden Betrieb.

**Leitgedanken (bitte nicht wegoptimieren):**
- Das Geld kommt aus Clipping-Kampagnen, nicht aus Plattform-Ausschüttungen. Tempo und Regelkonformität schlagen Feinschliff.
- Rechte sind der Engpass, nicht die Technik. Deshalb ist das Rechte-Register das Herz des Systems und der Kampagnen-Monitor Teil des kritischen Pfads.
- Lieber ein Clip weniger als ein gesperrter Account. Jede Prüfung ist fail-closed.
- Die ersten 48 Stunden laufen mit menschlicher Freigabe per Knopf. Das ist Absicht.

---

## 1. Harte Regeln (nicht verhandelbar)

- **R1 Rechte-Gate, fail-closed:** Kein Ingest, kein Render, kein Post ohne gültigen Eintrag in `permissions` für (Streamer, Quellplattform, Zielplattform, Sprache, Aufnahmezeitpunkt). Neue Einträge werden nur aktiv, nachdem Andy sie bestätigt hat (`confirmed_by_owner_at`). Standard ist „verboten".
- **R2 Nicht bauen:** automatische Account-Erstellung, gekaufte/gefälschte Views oder Interaktionen, Browser-Automatisierung von Kampagnen-Dashboards, Umgehung von Captchas oder Sperren, Proxy-Rotation zur Sperrumgehung, Massen-DMs.
- **R3 Kennzeichnung:** Jeder bezahlte Clip trägt in den ersten 3 Sekunden gut lesbar „Werbung" (DE) bzw. „Ad" (EN), „Werbung"/„Ad" am Anfang der Beschreibung und das Paid-Partnership-/Branded-Content-Kennzeichen der Plattform, sofern die Schnittstelle es bietet.
- **R4 Inhalte:** keine isolierten Cutscenes, keine Story-Enden/-Enthüllungen, kein Material von vor dem Release, keine grafische Gewalt in den ersten 15 Sekunden oder im Startbild, keine sexuellen Inhalte, keine Hassrede, keine Lizenzmusik (GTA-Radio).
- **R5 Ingest:** YouTube-Streams/-VODs werden nicht heruntergeladen. Der inoffizielle Live-Mitschnitt von Twitch/Kick (streamlink) ist per Konfiguration **aus** und nur aktiv, wenn Andy D2 ausdrücklich bejaht.
- **R6 Geheimnisse:** nur in `.env` (gitignored), nie in Logs, nie im Repo.
- **R7 Notbremse:** Telegram-Befehl `/stop` hält sofort alle Posts an (persistentes Flag, überlebt Neustarts).
- **R8 Nachvollziehbarkeit:** Jede Gate-Entscheidung und jeder Post landet mit Begründung in `audit_log`.
- **R9 Kostenbremse:** Tageslimit für API-Kosten (Voreinstellung 3 €); bei Erreichen nur noch Vorfilter, Meldung per Telegram.

---

## 2. Offene Entscheidungen für Andy (mit Voreinstellung)

| # | Frage | Voreinstellung |
|---|---|---|
| D1 | Wo läuft die Pipeline? Eigener Rechner (welches Betriebssystem, läuft er durch?) oder Linux-Server (4 Kerne, 8 GB RAM, ≥ 160 GB)? | Linux-Server, Docker Compose |
| D2 | Inoffiziellen Live-Mitschnitt (streamlink) für **Kampagnen-Streams** erlauben? Verstößt gegen Twitch-/Kick-Nutzungsbedingungen; ohne ihn ist Kampagnen-Clipping von Twitch praktisch nicht möglich (Konzept 6.2). | **Nein** |
| D3 | Welche Accounts existieren (Handles, Plattform, Sprache)? Sind sie mit dem Posting-Dienst verbunden? | 6 Accounts: EN/DE × TikTok/YouTube/Instagram |
| D4 | Posting-Dienst Zernio in Ordnung? | Ja |
| D5 | Start im Freigabe-Modus (Telegram-Knopf je Clip)? | Ja, bis < 5 % Ablehnungen über 50 Clips |
| D6 | Tageslimit API-Kosten? | 3 € |
| D7 | Transkription lokal (faster-whisper, 0 €) oder Groq (0,04 $/h)? | Groq, wenn kein Grafikprozessor vorhanden |

Benötigte Zugangsdaten (Andy legt an, du fragst nur die Namen der `.env`-Variablen ab): `ANTHROPIC_API_KEY`, `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET`, `KICK_CLIENT_ID`, `KICK_CLIENT_SECRET`, `ZERNIO_API_KEY`, `GROQ_API_KEY` (optional), `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `WHOP_USER_TOKEN` (optional, siehe V6).

---

## 3. Architektur

```
                 ┌────────────────────┐      ┌──────────────────────┐
                 │ M2 Kampagnen-Monitor│────▶│ Telegram (Andy)      │
                 └─────────┬──────────┘      │ Bestätigen/Freigeben │
                           ▼                 └──────────┬───────────┘
┌──────────────┐   ┌───────────────┐                    │
│ M3 Discovery │──▶│ M1 Rechte-    │◀───────────────────┘
│ Twitch/Kick  │   │ Register      │  (fail-closed, von allen Stufen befragt)
└──────┬───────┘   └───────┬───────┘
       ▼                   │
┌──────────────┐   ┌───────▼───────┐   ┌──────────────┐   ┌─────────────┐
│ M4 Ingest    │──▶│ M5 Signale →  │──▶│ M6 Redaktion │──▶│ M7 Renderer │
│ offiziell /  │   │ Kandidaten    │   │ Haiku→Sonnet │   │ FFmpeg+ASS  │
│ Ringpuffer   │   └───────────────┘   └──────────────┘   └──────┬──────┘
└──────────────┘                                                 ▼
┌──────────────┐   ┌───────────────┐   ┌──────────────┐   ┌─────────────┐
│ M10 Analytics│◀──│ Einreichung   │◀──│ M9 Publisher │◀──│ M8 Gate     │
│ + Lernen     │   │ (API/Telegram)│   │ Zernio       │   │ fail-closed │
└──────────────┘   └───────────────┘   └──────────────┘   └─────────────┘
```

**Stack:** Python 3.12, `uv`, SQLite (WAL) über SQLAlchemy oder schlichtes `sqlite3` + Migrationen, `httpx`, `pydantic` v2, `anthropic`-SDK, FFmpeg ≥ 6 mit libass, `streamlink` (nur hinter D2), `faster-whisper` oder Groq, `python-telegram-bot`, `pytest`. Ein Prozess mit asyncio-Workern und einer persistenten Job-Tabelle (kein Redis/Celery – unnötig für diese Größe). Deployment: Docker Compose, Neustart-Policy `unless-stopped`.

**Modelle:** `claude-haiku-5-5` (Vorfilter, Übersetzung), `claude-sonnet-5-5` (Redaktion mit Bildern, Facecam-Erkennung). System-Prompts cachen. Strukturierte Ausgabe über Tool-Use/JSON-Schema erzwingen und mit pydantic validieren.

---

## 4. Repo-Struktur

```
gta6-clips/
  README.md  docker-compose.yml  pyproject.toml  .env.example
  config/config.yaml            # siehe Abschnitt 8
  docs/DECISIONS.md  docs/RUNBOOK.md
  prompts/chefredakteur.md  prompts/prefilter.md  prompts/translate.md  prompts/facecam.md
  src/clips/
    core/      db.py  models.py  jobs.py  config.py  audit.py  costs.py  telegram.py
    rights/    registry.py  rules.py  cli.py
    campaigns/ monitor.py  sources/  submit.py
    discovery/ twitch.py  kick.py  prioritize.py  outreach.py
    ingest/    official_twitch.py  recorder.py  local_file.py  storage.py
    signals/   viewer_clips.py  chat.py  audio.py  asr.py  fuse.py
    editor/    prefilter.py  chief.py  schema.py
    render/    layout.py  captions.py  overlays.py  ffmpeg.py  variants.py
    gate/      checks.py  cutscene.py  music.py  language.py  dedupe.py
    publish/   zernio.py  pacing.py  captions_text.py
    analytics/ pull.py  learn.py  report.py
  tests/       (je Modul; Fixtures mit kurzen Testvideos)
  data/        (gitignored: db, buffer/, clips/, evidence/)
```

---

## 5. Datenmodell (SQLite)

```sql
CREATE TABLE streamers (
  id INTEGER PRIMARY KEY, display_name TEXT NOT NULL,
  platform TEXT NOT NULL CHECK (platform IN ('twitch','kick','youtube')),
  platform_user_id TEXT, login TEXT NOT NULL, language TEXT,          -- 'de','en'
  layout_json TEXT,              -- zwischengespeicherte Facecam-/Gameplay-Rechtecke
  credit_handle TEXT,            -- '@name' fürs Overlay
  status TEXT NOT NULL DEFAULT 'unknown' CHECK (status IN ('allowed','watch','blocked','unknown')),
  UNIQUE(platform, login));

CREATE TABLE campaigns (
  id INTEGER PRIMARY KEY, external_id TEXT, source TEXT,              -- 'content_rewards','reach','vyro','discord','direct'
  title TEXT, url TEXT, pay_model TEXT CHECK (pay_model IN ('cpm','pool','flat','none')),
  rate_per_1k_usd REAL, pool_usd REAL, min_payout_usd REAL, max_payout_usd REAL,
  min_views_threshold INTEGER, submit_deadline_minutes INTEGER,      -- z. B. 30
  audience_geo_rule TEXT, language_rule TEXT, ai_content_forbidden INTEGER DEFAULT 0,
  budget_left_usd REAL, starts_at TEXT, ends_at TEXT,
  status TEXT CHECK (status IN ('seen','joined','active','exhausted','ended','rejected')),
  raw_json TEXT, last_checked_at TEXT);

CREATE TABLE permissions (
  id INTEGER PRIMARY KEY, streamer_id INTEGER NOT NULL REFERENCES streamers(id),
  kind TEXT NOT NULL CHECK (kind IN ('campaign','direct_written','direct_oauth','public_statement')),
  campaign_id INTEGER REFERENCES campaigns(id),
  evidence_path TEXT, evidence_url TEXT,        -- Screenshot/PDF/Link; Pflicht
  footage_from TEXT, footage_until TEXT,        -- erlaubtes Aufnahmefenster
  valid_from TEXT NOT NULL, valid_until TEXT,
  target_platforms TEXT NOT NULL,               -- JSON-Liste: ["tiktok","youtube","instagram"]
  languages TEXT NOT NULL,                      -- JSON-Liste
  ingest_modes TEXT NOT NULL,                   -- JSON: ["official"] | ["official","recorder"]
  credit_required INTEGER DEFAULT 1, credit_text TEXT,
  required_hashtags TEXT, required_description TEXT,
  disclosure_required INTEGER DEFAULT 0,        -- 1 bei jeder Vergütung
  forbidden TEXT,                               -- JSON-Regeln: "negative_portrayal","logos",...
  translation_allowed INTEGER DEFAULT 0, compilation_allowed INTEGER DEFAULT 0,
  oauth_token_ref TEXT,                         -- Verweis auf verschlüsselt abgelegtes Token
  confirmed_by_owner_at TEXT,                   -- NULL = inaktiv
  revoked_at TEXT, notes TEXT);

CREATE TABLE blocklist (id INTEGER PRIMARY KEY, kind TEXT, value TEXT, reason TEXT, created_at TEXT);

CREATE TABLE accounts (
  id INTEGER PRIMARY KEY, platform TEXT, handle TEXT, language TEXT, brand TEXT,
  zernio_account_id TEXT, daily_cap INTEGER, min_gap_minutes INTEGER,
  status TEXT DEFAULT 'active', warmup_started_at TEXT);

CREATE TABLE streams (
  id INTEGER PRIMARY KEY, streamer_id INTEGER, platform_stream_id TEXT, title TEXT,
  game TEXT, started_at TEXT, ended_at TEXT, peak_viewers INTEGER, buffer_dir TEXT);

CREATE TABLE candidates (
  id INTEGER PRIMARY KEY, stream_id INTEGER, t_start REAL, t_end REAL, wall_start TEXT,
  signals_json TEXT, fused_score REAL, transcript_json TEXT,
  prefilter_json TEXT, chief_json TEXT, status TEXT, reject_reason TEXT);

CREATE TABLE clips (
  id INTEGER PRIMARY KEY, candidate_id INTEGER, permission_id INTEGER, variant TEXT,
  language TEXT, file_path TEXT, duration REAL, layout TEXT, caption_style TEXT,
  hook_text TEXT, gate_json TEXT, gate_passed INTEGER, approved_by TEXT, created_at TEXT);

CREATE TABLE posts (
  id INTEGER PRIMARY KEY, clip_id INTEGER, account_id INTEGER, title TEXT, description TEXT,
  hashtags TEXT, is_paid INTEGER, scheduled_at TEXT, posted_at TEXT, platform_post_id TEXT,
  url TEXT, status TEXT, error TEXT, idempotency_key TEXT UNIQUE);

CREATE TABLE submissions (
  id INTEGER PRIMARY KEY, post_id INTEGER, campaign_id INTEGER, method TEXT,   -- 'api','manual'
  due_at TEXT, submitted_at TEXT, status TEXT, approved_views INTEGER, payout_usd REAL);

CREATE TABLE metrics (post_id INTEGER, pulled_at TEXT, views INTEGER, likes INTEGER,
  comments INTEGER, shares INTEGER, avg_watch_s REAL);

CREATE TABLE jobs (id INTEGER PRIMARY KEY, kind TEXT, payload TEXT, run_at TEXT,
  attempts INTEGER DEFAULT 0, status TEXT, last_error TEXT);

CREATE TABLE audit_log (id INTEGER PRIMARY KEY, at TEXT, actor TEXT, action TEXT,
  subject TEXT, decision TEXT, reason TEXT, details_json TEXT);
```

Zentrale Funktion (überall benutzt):
`rights.check(streamer_id, source_platform, target_platform, language, recorded_at, ingest_mode) -> Decision(allowed: bool, permission_id, rules, reason)`. Verboten, wenn: kein bestätigter Eintrag, widerrufen, außerhalb `valid_*` oder `footage_*`, Plattform/Sprache/Ingest-Modus nicht gelistet, Streamer auf Sperrliste, Kampagne nicht `active`.

---

## 6. Module

### M0 Fundament
Konfiguration, DB-Migrationen, Job-Schleife mit Wiederholungen (exponentiell, max. 5), strukturierte Logs, Kostenzähler je Modellaufruf, Telegram-Bot: `/status`, `/pause`, `/resume`, `/stop`, `/rights`, Inline-Knöpfe „Freigeben/Ablehnen", Tagesbericht.
**Fertig, wenn:** `docker compose up` startet, `/status` antwortet, `/stop` blockiert Posts auch nach Neustart (Test).

### M1 Rechte-Register
CLI: `rights add-streamer`, `rights add-permission` (Nachweisdatei Pflicht), `rights confirm`, `rights revoke`, `rights list`, `rights import seed.yaml`. Seed-Datei aus Konzept 2.2 erzeugen – alle Einträge mit Status `watch` oder `blocked`, **keiner aktiv**.
OAuth-Onboarding für direkte Erlaubnis: kleine Seite/Link, über den ein Streamer die Twitch-App autorisiert (Scopes laut V3) – Token verschlüsselt ablegen, Eintrag `direct_oauth`. Alternativ Editor-Rolle für Andys Twitch-Account.
**Fertig, wenn:** Tests belegen Standard „verboten" für jede fehlende/abgelaufene/unbestätigte Kombination.

### M2 Kampagnen-Monitor (kritischer Pfad)
Alle 15–30 Minuten Quellen prüfen: Content-Rewards-Verzeichnis, clyper.io-Programme, streamclipping.ai (Reihenfolge nach V7: zuerst offizielle Schnittstellen/Feeds, dann schonendes Abrufen öffentlicher Seiten unter Beachtung von robots.txt und Nutzungsbedingungen; als Ausweichlösung ein fertiger Apify-Actor). Treffer bei Schlüsselwörtern (`gta`, `gta 6`, `gta vi`, `grand theft auto`) oder Streamer-Namen aus `streamers`. Neue/geänderte Kampagnen → `campaigns` (`seen`) → Telegram mit Rate, Budget, Regeln, Link, Knöpfe „Beigetreten" / „Ignorieren". Nach „Beigetreten": geführter Dialog füllt die Regelfelder; daraus entsteht eine `permission` im Entwurf, die Andy bestätigt. Budget-Stand regelmäßig prüfen; bei `exhausted`/`ended` Posting für die Kampagne stoppen.
**Fertig, wenn:** eine simulierte neue Kampagne binnen eines Zyklus in Telegram erscheint und nach Bestätigung `rights.check` für ihren Streamer und ihr Zeitfenster erlaubt.

### M3 Discovery
Twitch Helix: Spiel-ID für „Grand Theft Auto VI" ermitteln, `Get Streams` nach Spiel (und Sprache), alle 2 Minuten. Kick: offizielle API, Livestreams nach Kategorie. Abgleich mit Register → Beobachtungsliste, priorisiert nach `Zuschauer × Vergütungsfaktor × Frische`. Nebenprodukt `outreach.py`: täglich CSV mit deutschsprachigen Kanälen (300–5.000 Zuschauer, nicht im Register) plus Anschreiben (Anhang A). Kein automatischer Versand.

### M4 Ingest
Drei Adapter hinter einer Schnittstelle `get_media(stream, t_start, t_end) -> Path`:
- `official_twitch`: für `direct_oauth`/Editor – „Create Clip" bzw. „Clip from VOD" und „Get Clips Download" (Parameter laut V3).
- `recorder` (nur D2 = ja **und** `ingest_modes` enthält `recorder`): streamlink, beste Qualität, 60-Sekunden-Segmente, Ringpuffer 3 Stunden je Stream, maximal 6 parallel, automatische Wiederaufnahme bei Abbruch, Werbeblöcke erkennen und verwerfen.
- `local_file`: für Tests und für Footage, das eine Kampagne selbst bereitstellt.
`storage.py`: Plattenwächter (unter 15 % frei → älteste Puffer löschen, unter 8 % → Aufnahme pausieren + Telegram), Clips nach 14 Tagen löschen.

### M5 Signale und Kandidaten
Pro Sekunde ein Wert je Signal, z-normalisiert über ein gleitendes 20-Minuten-Fenster:
- `viewer_clips`: Twitch „Get Clips" je Kanal im Minutentakt; Dichte und Views neu erstellter Clips (nur Metadaten).
- `chat`: Nachrichten/Sekunde, Emote-/Wortspitzen (`LUL`, `KEKW`, `OMEGALUL`, `W`, `clip`, `LMAO`, deutsche Entsprechungen). Twitch-Chat lesend; Kick nur, wenn es einen offiziellen Weg gibt (V4).
- `audio`: Lautheit pro Sekunde (ffmpeg `ebur128`/`astats`), Sprünge; optional Lach-/Schrei-Klassifikation.
- `asr`: nur auf Kandidatenfenstern – Schlüsselwörter, Ausrufe, Sprechtempo.
Fusion: gewichtete Summe (Startgewichte: viewer_clips 0,35 · chat 0,30 · audio 0,25 · asr 0,10; in `config.yaml`), Spitzenerkennung mit ≥ 45 Sekunden Abstand, Kandidatenfenster [Spitze − 30 s, Spitze + 15 s]. Fehlt ein Signal (z. B. kein Chat), Gewichte renormieren.
**Fertig, wenn:** auf einem 30-Minuten-Testvideo mit drei markierten Momenten mindestens zwei unter den Top 5 landen.

### M6 Redaktion
1. **Vorfilter (Haiku):** Eingabe Transkript mit Zeitstempeln + Signalwerte + Streamer/Sprache. Ausgabe `keep`, `rough_score`, `reason`. Verwirft ca. 60–75 %.
2. **Chefredakteur (Sonnet, mit Bildern):** Transkript (Wortzeiten), Signale, 6 Standbilder (Start, +1 s, +3 s, +7 s, Mitte, Ende; lange Kante 768 px), Regeln der Permission, Zielkonten. Ausgabe nach Schema (Abschnitt 7). Validieren; bei Schemafehler einmal wiederholen, dann verwerfen.
Schwelle: `score_total ≥ 70` und keine harte Flagge → weiter. Tagesobergrenze je Konto beachten; bei Überangebot die besten zuerst.

### M7 Renderer
Ausgabe 1080 × 1920, 30 fps, H.264 High, AAC 160 kbit/s, Lautheit −14 LUFS (`loudnorm`), Länge laut Redaktion (Ziel 18–45 s, hart 8–60 s, Kampagnen-Mindestlängen beachten).
- **Layout:** `split_facecam` (oben ca. 38 % Facecam-Ausschnitt, unten Gameplay), `gameplay_blurpad` (Gameplay mittig, unscharfer Hintergrund), `gameplay_crop` (Mittelausschnitt). Facecam-Rechteck einmal je Streamer/Stream per Sonnet aus einem Standbild bestimmen (`prompts/facecam.md`, Ausgabe Bounding-Box normalisiert), in `streamers.layout_json` speichern, alle 30 Minuten oder bei Szenenwechsel der Overlay-Anordnung neu prüfen. Chatfenster mit Nutzernamen nie im Bild.
- **Untertitel:** ASS mit Wortzeiten, 2–3 Wörter gleichzeitig, aktives Wort farbig, drei Stilvorlagen im Wechsel. Übersetzte Untertitel als Phrasen (Haiku, `prompts/translate.md`, Slang sinngemäß, Eigennamen unverändert), nur wenn `translation_allowed`.
- **Overlays:** Hook-Text in den ersten ca. 2,5 s; dauerhafte kleine Quellenangabe „@Streamer"; bei bezahlten Clips „Werbung"/„Ad" in den ersten 3 s gut lesbar; Zoom-Akzente an 1–3 von der Redaktion markierten Stellen; optional Schleifen-Ende.
- **Sicherheitszonen:** Text nicht in den oberen ca. 12 %, unteren ca. 22 % und rechten ca. 12 % (Startwerte, je Plattform prüfen).
- **Variation:** Stil, Hook-Position und Layout pro Clip aus der Konfiguration gewichtet wählen, damit der Kanal nicht nach Schablone aussieht.
**Fertig, wenn:** ein Testkandidat in < 60 s zu einer abspielbaren Datei wird, die `ffprobe`-Prüfungen (Auflösung, Länge, Lautheit ± 1 LU) besteht.

### M8 Compliance-Gate
Jede Prüfung liefert `pass | fail | review` + Begründung; ein `fail` stoppt, `review` geht an Telegram. Reihenfolge billig → teuer:
1. `rights.check` erneut (Zustand kann sich geändert haben). 2. Aufnahmezeit ≥ Release. 3. Länge/Format/Kampagnen-Pflichtfelder (Hashtags, Credit, Kennzeichnung vorhanden). 4. Duplikat (Zeitüberlappung derselben Quelle, Ähnlichkeit des Transkripts, bereits gepostete Momente anderer Streamer nur bei Vergleichsformaten). 5. Wortlisten Hassrede/Beleidigung (DE/EN) → `fail`; starke Flüche in den ersten Sekunden → `review`. 6. Cutscene: schwarze Balken (`cropdetect`), Flaggen der Redaktion (`cutscene_risk`, `story_spoiler_risk`); Schwelle streng (≥ 0,3 → `fail`). 7. Gewalt in den ersten 15 s / Startbild (Flagge der Redaktion) → Einstieg verschieben, sonst `fail`. 8. Musik: Redaktionsflagge + einfache Audio-Heuristik; laufendes Radio → `fail` oder Passage stumm, wenn sie < 20 % des Clips ausmacht. 9. Sexuelle Inhalte, Minderjährige, erkennbare Dritte (Redaktionsflaggen) → `fail`. 10. Kampagnenregeln (`forbidden`, `ai_content_forbidden` → dann **nicht** über diese Pipeline posten, nur melden).
Im Freigabe-Modus erhält Andy zusätzlich jeden bestandenen Clip mit Vorschau.

### M9 Publisher und Einreichung
Zernio-Adapter (Felder laut V1): Upload, Post je Konto, Sichtbarkeit öffentlich, Kennzeichen für bezahlte Inhalte setzen (TikTok: Branded-Content-Schalter; Instagram: Paid-Partnership; YouTube: bezahlte Produktplatzierung – jeweils nur, wenn der Dienst das Feld durchreicht; sonst bleibt R3 über Bild und Text erfüllt und der Clip geht in `review`). Idempotenzschlüssel je (Clip, Konto). `pacing.py`: Tagesobergrenze, Mindestabstand, Zufallsstreuung, Ruhezeiten je Sprache, Warm-up-Rampe (3 → 8 pro Tag über 7 Tage).
Texte: Titel ≤ 90 Zeichen, Beschreibung mit Quellenangabe und Pflichtangaben, 3–5 Hashtags, keine irreführenden Titel.
Einreichung: wenn V6 positiv → `campaigns/submit.py` per Whop-API; sonst Telegram-Nachricht mit Post-Link, Kampagnen-Link und Restzeit, Erinnerung 10 Minuten vor Fristende, Knopf „Eingereicht".
**Fertig, wenn:** ein Testclip auf einem Testkonto öffentlich erscheint, die URL gespeichert ist und der Einreichungs-Job mit Frist angelegt wurde.

### M10 Analytics und Lernen (nach dem Launch)
Metriken nach 1 h, 6 h, 24 h, 72 h. Tagesbericht: Posts, Views, beste Clips, Ablehnungen, Kosten, geschätzter Kampagnenerlös. Wöchentlich: Zusammenhang Signale ↔ Views, Gewichte in engen Grenzen anpassen; die besten und schlechtesten Hooks als Beispiele in den Redaktions-Prompt (max. 6). Gesperrte/abgelehnte Clips mit Grund in eine Negativliste.

### M11 Betrieb
Healthcheck, Log-Rotation, tägliches DB-Backup, `docs/RUNBOOK.md` (Start, Stopp, neue Erlaubnis eintragen, Kampagne aktivieren, Störungen).

---

## 7. System-Prompt „Chefredakteur" (`prompts/chefredakteur.md`)

```text
Du bist Chefredakteur eines Kurzvideo-Kanals für Highlight-Clips aus GTA-6-Streams.
Du bewertest GENAU EINEN Kandidaten und entscheidest, ob und wie er als Kurzvideo erscheint.
Du bist streng: Im Zweifel ablehnen. Ein schwacher oder riskanter Clip schadet dem Kanal mehr, als er nützt.

EINGABE
- streamer, quelle (Plattform, Stream-ID), sprache_original
- transkript mit Wort-Zeitstempeln (Sekunden relativ zum Kandidatenfenster)
- signale (Zuschauer-Clips, Chat, Audio) als Zeitreihe
- standbilder: Start, +1 s, +3 s, +7 s, Mitte, Ende
- erlaubnis: Zielplattformen, Sprachen, Übersetzung erlaubt?, Pflicht-Hashtags, Verbote, bezahlt ja/nein
- zielkonten: Liste (Plattform, Sprache)
- beispiele (optional): frühere gute und schlechte Clips mit Kennzahlen

AUFGABE
1. Finde den besten Ausschnitt im Fenster: Beginne so spät wie möglich (direkt am Auslöser, kein Vorlauf),
   ende ca. 2–3 Sekunden NACH der Reaktion/Pointe. Ziel 18–45 s, erlaubt 8–60 s. Schneide an Wortgrenzen.
2. Bewerte nach der Rubrik (jeweils 0–10, ganze Zahlen):
   - viral_potenzial: Würde ein Fremder das weiterschicken?
   - hook_staerke: Passiert in den ersten 2 Sekunden etwas, das zum Weiterschauen zwingt?
   - payoff: Gibt es eine klare Pointe/Auflösung im Clip?
   - verstaendlichkeit: Ohne Vorwissen über Stream und Spiel verständlich?
   - originalitaetspotenzial: Lässt sich durch Hook, Kontextzeile, Untertitel/Übersetzung echter Mehrwert ergänzen?
   score_total = round(10 * (0.30*viral + 0.25*hook + 0.20*payoff + 0.15*verstaendlichkeit + 0.10*originalitaet))
3. Setze Risikowerte (0.0–1.0) anhand von Transkript UND Standbildern:
   - cutscene_risk: Filmsequenz (schwarze Balken, kein HUD/keine Minimap, Kameraführung, Dialog zwischen Spielfiguren)
   - story_spoiler_risk: Missionsende, Tod/Verrat/Enthüllung, neue Hauptfigur, Schauplatzwechsel der Handlung
   - gewalt_erste_15s: grafische Gewalt (Blut, Hinrichtung, Gewalt an Wehrlosen) in den ersten 15 s oder im Startbild
   - musik_risk: lizenzierte Musik hörbar (Autoradio, Club) – Hinweise im Transkript/Bild
   - sexual_risk, hassrede_risk, dritte_personen_risk, negativdarstellung_risk (Streamer wird bloßgestellt/verleumdet)
   Wenn gewalt_erste_15s > 0.3: verschiebe den Einstieg oder lehne ab.
4. Schreibe Texte:
   - hook_text: max. 7 Wörter, konkret, kein Clickbait, das der Clip nicht einlöst, keine Spoiler, GROSSSCHREIBUNG erlaubt.
     Bevorzuge konkrete Fragen, Zahlen, benannte Situationen. Verboten: vage Formeln („Du glaubst nicht ...").
   - titel_de, titel_en: max. 90 Zeichen, sachlich-neugierig, Streamer-Name enthalten.
   - beschreibung_de, beschreibung_en: 1–2 Sätze + Quellenzeile „Clip: @<handle> (<plattform>)".
     Bei bezahlt = true beginnt die Beschreibung mit „Werbung | " bzw. „Ad | ".
   - hashtags: 3–5, Pflicht-Hashtags zuerst, sonst #gta6 #gtavi + 1–2 spezifische. Keine irreführenden Tags.
   - kontextzeile (optional, max. 8 Wörter): Was man wissen muss, um den Moment zu verstehen.
   - zoom_punkte: 0–3 Zeitpunkte (Sekunden), an denen ein kurzer Zoom die Pointe betont.
5. Wähle zielplattformen aus den erlaubten. Wähle sprachvarianten: Originalsprache immer;
   Übersetzung nur, wenn erlaubt und ein passendes Zielkonto existiert.
6. entscheidung: "post" nur, wenn score_total >= 70 UND cutscene_risk < 0.3 UND story_spoiler_risk < 0.3
   UND kein anderer Risikowert >= 0.5. Sonst "reject" mit kurzer Begründung.

REGELN
- Erfinde nichts. Wenn Transkript und Bilder nicht reichen, um ein Risiko auszuschließen: Risiko hoch ansetzen.
- Beurteile nur, was im Fenster liegt. Keine Annahmen über den Rest des Streams.
- Keine Wertung der Person des Streamers; Texte bleiben freundlich-neutral.
- Antworte ausschließlich über das Werkzeug `submit_decision` im vorgegebenen Schema.
```

**JSON-Schema (`editor/schema.py`, als Tool-Input-Schema):**

```json
{
  "type": "object",
  "required": ["quelle","start","ende","rubrik","score_total","risiken","hook_text","titel_de","titel_en",
               "beschreibung_de","beschreibung_en","hashtags","zielplattformen","sprachvarianten","entscheidung","begruendung"],
  "properties": {
    "quelle": {"type":"object","required":["plattform","streamer","stream_id","kandidat_id"],
      "properties":{"plattform":{"type":"string"},"streamer":{"type":"string"},"stream_id":{"type":"string"},"kandidat_id":{"type":"integer"}}},
    "start": {"type":"number","description":"Sekunden relativ zum Kandidatenfenster"},
    "ende": {"type":"number"},
    "rubrik": {"type":"object","required":["viral_potenzial","hook_staerke","payoff","verstaendlichkeit","originalitaetspotenzial"],
      "properties":{"viral_potenzial":{"type":"integer","minimum":0,"maximum":10},"hook_staerke":{"type":"integer","minimum":0,"maximum":10},
        "payoff":{"type":"integer","minimum":0,"maximum":10},"verstaendlichkeit":{"type":"integer","minimum":0,"maximum":10},
        "originalitaetspotenzial":{"type":"integer","minimum":0,"maximum":10}}},
    "score_total": {"type":"integer","minimum":0,"maximum":100},
    "risiken": {"type":"object","required":["cutscene_risk","story_spoiler_risk","gewalt_erste_15s","musik_risk","sexual_risk","hassrede_risk","dritte_personen_risk","negativdarstellung_risk"],
      "additionalProperties":{"type":"number","minimum":0,"maximum":1}},
    "hook_text": {"type":"string","maxLength":60},
    "kontextzeile": {"type":"string","maxLength":70},
    "titel_de": {"type":"string","maxLength":90}, "titel_en": {"type":"string","maxLength":90},
    "beschreibung_de": {"type":"string","maxLength":300}, "beschreibung_en": {"type":"string","maxLength":300},
    "hashtags": {"type":"array","items":{"type":"string"},"minItems":3,"maxItems":5},
    "zoom_punkte": {"type":"array","items":{"type":"number"},"maxItems":3},
    "layout_empfehlung": {"type":"string","enum":["split_facecam","gameplay_blurpad","gameplay_crop"]},
    "zielplattformen": {"type":"array","items":{"type":"string","enum":["tiktok","youtube","instagram","snapchat"]}},
    "sprachvarianten": {"type":"array","items":{"type":"string","enum":["de","en"]}},
    "entscheidung": {"type":"string","enum":["post","reject"]},
    "begruendung": {"type":"string","maxLength":400}
  }
}
```

Der Code prüft die Schwellen aus Schritt 6 zusätzlich selbst – dem Modell wird nicht blind vertraut.

---

## 8. Konfiguration (`config/config.yaml`, Auszug)

```yaml
mode: review            # review | auto
release_at: "2026-11-19T00:00:00+01:00"
ingest: { allow_recorder: false, buffer_hours: 3, max_parallel: 6, allow_youtube_download: false }
signals: { weights: { viewer_clips: 0.35, chat: 0.30, audio: 0.25, asr: 0.10 }, min_peak_gap_s: 45, window: [-30, 15] }
editor: { prefilter_model: claude-haiku-5-5, chief_model: claude-sonnet-5-5, min_score: 70, max_chief_calls_per_day: 60 }
gate: { cutscene_max: 0.3, spoiler_max: 0.3, other_risk_max: 0.5, no_violence_first_s: 15 }
render: { fps: 30, lufs: -14, target_len_s: [18, 45], hard_len_s: [8, 60], caption_styles: [a, b, c] }
pacing: { warmup_days: 7, start_per_day: 3, max_per_day: 8, min_gap_minutes: 90, jitter_minutes: 20,
          instagram_max_per_day: 4 }
costs: { daily_limit_eur: 3.0 }
storage: { clip_retention_days: 14, min_free_pct_pause: 8, min_free_pct_prune: 15 }
transcription: { provider: groq, model: whisper-large-v3-turbo }
```

---

## 9. Bauplan mit Zeitfenstern

| Block | Wann | Inhalt | Abnahme |
|---|---|---|---|
| 1 | Mo Abend (2–3 h) | Abschnitt 11 prüfen · Open-Source-Projekt aus Konzept Q25 30 Minuten bewerten (taugt es als Basis für M5/M7? AGPL-3.0 beachten: private Nutzung in Ordnung, keine Weitergabe/kein Dienst ohne Quelltext-Offenlegung) · M0 · M1 mit Seed | Bot antwortet, Rechte-Tests grün |
| 2 | Di | M2 (einfache Version) · M3 · M4 (`local_file`, `official_twitch`; `recorder` nur hinter Schalter) · M5 (Audio + Zuschauer-Clips, danach Chat) | Kampagnen-Alarm kommt an; Kandidaten aus Testvideo |
| 3 | Di Abend/Mi früh | M6 · M7 | Testkandidat → fertiger 9:16-Clip mit Untertiteln, Hook, Credit |
| 4 | Mi | M8 · M9 (Freigabe-Modus) · Ende-zu-Ende-Probe auf Testkonto · Runbook | Ein freigegebener Clip ist öffentlich, Einreichungs-Job läuft |
| 5 | Do–So | Betrieb begleiten, Fehler beheben, Chat-Signal, Schwellen justieren, Umschalten auf `auto` nach D5 | < 5 % Ablehnungen über 50 Clips |
| 6 | Woche 2+ | M10, Vergleichsformate (nur mit `compilation_allowed`), deutsche Untertitel, ggf. Snapchat | Tagesbericht, Lernschleife |

Wenn Block 3 bis Mittwochmittag nicht steht: Renderer auf **ein** Layout und **einen** Untertitelstil reduzieren; Variation später.

---

## 10. Andys Aufgaben (du erinnerst ihn daran)

**Einmalig, vor Donnerstag:** Entscheidungen D1–D7 · Gewerbeanmeldung anstoßen, Nebentätigkeit mit Arbeitgeber klären · 6 Accounts von Hand anlegen, Impressum-Link in jede Bio · Konten beim Posting-Dienst verbinden · Content-Rewards/Whop-Konto, Socials verbinden · API-Zugänge anlegen, `.env` füllen · Discords der Kampagnen-Betreiber beitreten · Outreach an 30 deutsche Streamer (Anhang A), Antworten als Nachweis ablegen und per `rights add-permission` eintragen.
**Täglich (10–20 Minuten):** Kampagnen-Alarme entscheiden · Freigaben/Zweifelsfälle · Einreichungen (falls nicht per API) · Tagesbericht ansehen.
**Sofort bei:** Löschaufforderung, Sperre, Beschwerde eines Streamers → `/stop`, `rights revoke`, Clips löschen.

---

## 11. Prüfliste: vor dem Bauen gegen offizielle Doku verifizieren

| # | Zu prüfen | Stand der Recherche (16.11.) |
|---|---|---|
| V1 | Zernio-API: Endpunkte, Upload, Felder je Plattform (Sichtbarkeit, Branded-Content/Paid-Partnership, YouTube-Shorts), Limits, ob Posts sofort öffentlich sind (auditierte Apps), Analytics | Preise: 2 Konten gratis, Konto 3–10 je 6 $/Monat, Posts unbegrenzt; unterstützt TikTok, YouTube, Instagram, Snapchat. Formatdetails nicht bestätigt |
| V2 | TikTok: unauditierte API-Clients posten nur privat; Tageslimits je Konto | Bestätigt (Content Sharing Guidelines) – deshalb Dienst mit auditierter App |
| V3 | Twitch Helix: „Get Streams", „Get Clips", „Create Clip", „Clip from VOD", „Get Clips Download" – Scopes (`channel:manage:clips`, `editor:manage:clips`), Limits, Hochformat-Download | Download nur mit Autorisierung von Broadcaster/Editor; allgemein verfügbar seit Okt. 2025 |
| V4 | Kick: offizielle API `api.kick.com/public/v1` – Livestreams nach Kategorie, Chat/Clips offiziell? | Livestreams/Kategorien offiziell; Clips nur über inoffizielle Endpunkte gesehen → nicht nutzen |
| V5 | YouTube: Uploads aus ungeprüften API-Projekten privat gesperrt; 100 Uploads/Tag | Doku widersprüchlich → als gesperrt behandeln, über Dienst posten |
| V6 | Whop: Lassen sich Content-Rewards-Einreichungen per API erledigen (`POST /bounty_submissions`, Nutzer-Token)? Erlauben die Bedingungen automatisierte Einreichung? | Bounties-API dokumentiert, Bezug zu Content Rewards unbelegt. Wenn unklar: manueller Weg |
| V7 | Kampagnen-Quellen: offizielle Feeds/Schnittstellen? robots.txt/Bedingungen? | Verzeichnis öffentlich einsehbar; fertige Apify-Actors existieren |
| V8 | Instagram: 100 API-Posts/24 h, `is_paid_partnership`, Kontotyp | Bestätigt in Meta-Doku (Stand 2026) |
| V9 | Claude-Preise und Modell-IDs | Haiku 5.5: 0,10/0,50 $ je Mio. Tokens (bis 100.000 Tokens Prompt); Sonnet 5.5: 2/10 $; Opus 5.5: 4/20 $ |
| V10 | Groq Whisper Turbo: Preis, Dateigröße, Wortzeitstempel | 0,04 $/Stunde, max. 100 MB je Datei |
| V11 | YouTube-Regel zu grafischer Gewalt: gilt sie für Shorts? | Für Videos bestätigt (7 s / 15 s), für Shorts offen → so behandeln, als gälte sie |
| V12 | Sicherheitszonen und Maximal-/Mindestlängen je Plattform; Spotlight-Mindestlänge | Startwerte aus Abschnitt 6/M7 sind Annahmen |

---

## Anhang A: Anschreiben für deutsche Streamer (Andy versendet selbst)

> Betreff: Kostenlose GTA-6-Clips von deinen Streams – darf ich?
>
> Hi <Name>, ich baue gerade einen deutschen Kanal für GTA-6-Highlights (TikTok, Shorts, Reels) und würde gern die besten Momente aus deinen Streams als Kurzclips posten – immer mit deinem Namen im Bild und Link zu deinem Kanal, kostenlos für dich.
> Was ich brauche: ein kurzes „Ja" von dir als Antwort auf diese Nachricht. Wenn du magst, kannst du zusätzlich meine Twitch-App autorisieren oder mich als Editor eintragen – dann nutze ich nur die offiziellen Twitch-Clip-Funktionen.
> Regeln, an die ich mich halte: keine Story-Spoiler, keine Cutscenes, nichts, was dich schlecht dastehen lässt; du kannst jeden Clip löschen lassen und die Erlaubnis jederzeit widerrufen.
> Passt das für dich? Gern auch mit Einschränkungen (nur bestimmte Plattformen, nur bestimmte Streams).
> Viele Grüße, Andy · <Impressum-Link>

Eintrag im Register: `kind=direct_written`, Nachweis = Screenshot/Export der Antwort, `target_platforms` und Einschränkungen wie zugesagt, `disclosure_required=0`, `translation_allowed`/`compilation_allowed` nur, wenn ausdrücklich erlaubt.

## Anhang B: Was bewusst nicht im MVP ist
KI-Sprecher/-Kommentar · Snapchat · X · automatische Vergleichsformate · automatische Gewichtsanpassung · mehrere Server · eigene Plattform-Audits (TikTok/YouTube) – letztere lohnen erst, wenn das Projekt nach 30 Tagen weiterläuft.
