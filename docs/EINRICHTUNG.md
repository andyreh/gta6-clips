# Einrichtung – was Andy von Hand erledigt

Reihenfolge = Dringlichkeit. Häkchen setzen, wenn erledigt. Accounts immer von Hand anlegen (nicht automatisieren).

---

## 0. So füllst du die `.env` (gilt für alle Schritte unten)

Die Datei liegt schon im Projektordner (`/Users/andy/Developer/gta6-clips/.env`), alle Werte sind leer.

1. Programm **Terminal** öffnen (Spotlight: Cmd + Leertaste, „Terminal“ tippen, Enter).
2. Diesen Befehl einfügen und Enter drücken – die Datei öffnet sich in TextEdit:
   ```bash
   open -e /Users/andy/Developer/gta6-clips/.env
   ```
3. Hinter das `=` den Wert einfügen. **Keine Anführungszeichen, keine Leerzeichen**, eine Zeile pro Wert:
   ```
   TELEGRAM_BOT_TOKEN=123456789:AAH...
   ```
4. Cmd + S speichern, TextEdit schließen. Nach jedem neuen Wert einfach wieder öffnen und ergänzen.

Die Datei nie verschicken, nicht in Chats kopieren. Claude liest sie nicht – sag einfach „Telegram ist eingetragen“.

---

## 1. Heute Abend (braucht Block 1)

### 1.1 Telegram-Bot → `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
- [ ] In Telegram **@BotFather** öffnen → `/newbot` → Name (z. B. „Clip Pipeline“) → Benutzername, der auf `bot` endet.
- [ ] BotFather schickt einen Token (`123456789:AA...`) → in `.env` bei `TELEGRAM_BOT_TOKEN`.
- [ ] Deinen neuen Bot öffnen und **Start** drücken (sonst darf er dir nicht schreiben).
- [ ] Chat-ID: **@userinfobot** öffnen, Start drücken, er antwortet mit `Id: 12345678` → diese Zahl bei `TELEGRAM_CHAT_ID`.

### 1.2 Claude-API → `ANTHROPIC_API_KEY`
- [ ] platform.claude.com (früher console.anthropic.com) → einloggen → **Settings → Billing**: 20–30 $ Guthaben aufladen.
- [ ] **Settings → Limits**: Monatslimit auf 40 $ setzen (zweite Sicherung zusätzlich zu unserem 3-€-Tageslimit).
- [ ] **Settings → API Keys → Create Key**, Name „gta6-clips“ → Schlüssel (`sk-ant-...`) sofort in `.env` bei `ANTHROPIC_API_KEY` (wird nur einmal angezeigt).

### 1.3 Twitch-Entwickler-App → `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET`
- [ ] Auf twitch.tv mit deinem Account einloggen. **Zwei-Faktor-Anmeldung** muss aktiv sein (Einstellungen → Sicherheit und Datenschutz).
- [ ] dev.twitch.tv/console/apps → **Register Your Application**:
  - Name: frei, muss eindeutig sein (z. B. „leonida-clips-andy“)
  - OAuth Redirect URLs: `http://localhost:8765/oauth/twitch/callback`
  - Category: **Application Integration**
  - Client Type: **Confidential**
  - Meldung „Weiterleitungs-URIs müssen das HTTPS-Protokoll nutzen“: meist kommt sie von der **leeren zweiten Zeile** → dort „Entfernen“ klicken. Bleibt die Meldung, stattdessen `https://localhost:8765/oauth/twitch/callback` eintragen (Claude stellt den Code darauf um).
- [ ] Erstellen → **Manage** → Client-ID kopieren → `TWITCH_CLIENT_ID`; **New Secret** → `TWITCH_CLIENT_SECRET`.

### 1.4 Mac vorbereiten
- Docker brauchst du **nicht** zu installieren: Die Pipeline läuft direkt auf dem Mac (siehe `docs/DECISIONS.md`).
- [ ] Systemeinstellungen → **Batterie** (bzw. Energie) → „Automatischen Ruhezustand verhindern, wenn das Display aus ist“ **an**. Mac ab Mittwoch am Netzteil lassen.
- [ ] Mindestens **40 GB frei** halten (aktuell 48 GB – passt).

---

## 2. Dienstag früh (braucht Block 2)

### 2.1 Groq → `GROQ_API_KEY`
- [ ] console.groq.com → Account anlegen → **API Keys → Create API Key** → `GROQ_API_KEY`.
- [ ] Optional **Billing** hinterlegen (Dev-Tier: größere Dateien, höhere Limits). Kosten bei uns: Cent-Beträge.

### 2.2 Kick-Entwickler-App → `KICK_CLIENT_ID`, `KICK_CLIENT_SECRET`
- [ ] kick.com einloggen, **Zwei-Faktor** aktivieren.
- [ ] Einstellungen → **Developer** → **Create App**:
  - Redirect URL: `http://localhost:8765/oauth/kick/callback`
  - Scopes: `user:read`, `channel:read`, `events:subscribe`
- [ ] Client-ID und Client-Secret → `.env`.

---

## 3. Bis Dienstagabend: Accounts (D3) – 6 Stück, 2 Marken

Namensschema neutral, ohne „Rockstar“, „official“ oder Streamer-Namen, kein Rockstar-Logo im Profilbild. Vorschlag: **Leonida Clips** (EN) und **Leonida Clips DE**. Ist ein Handle vergeben: z. B. `leonidaclips`, `leonida.clips`, `leonidaclipsde`.
Am besten **zwei E-Mail-Adressen** (eine je Marke) und alles am **Smartphone** anlegen. Notiere die Handles in Abschnitt 6 unten.

### 3.1 TikTok (EN + DE)
- [ ] TikTok-App → neues Konto mit E-Mail der Marke. Zweites Konto: Profil → Name oben antippen → **Konto hinzufügen**.
- [ ] Je Konto: Profil → ☰ → **Einstellungen und Datenschutz → Konto → Zu Business-Konto wechseln**, Kategorie „Gaming“.
- [ ] Profilbild, Name, Bio (EN englisch, DE deutsch), Impressum-Link in die Bio (siehe 5.2).
- [ ] 1–2 Tage normal nutzen: GTA-Videos ansehen, liken, folgen. Noch nichts posten.

### 3.2 Instagram (EN + DE)
- [ ] Instagram-App → neues Konto je Marke (Profil → Benutzername oben → **Konto hinzufügen**).
- [ ] Je Konto: Einstellungen → **Kontoart und Tools → Zu professionellem Konto wechseln → Creator**, Kategorie „Gamer“ bzw. „Videospiel“.
- [ ] **Facebook-Seite je Marke** anlegen (facebook.com/pages/create, Name wie die Marke) und in den Seiteneinstellungen → **Verknüpfte Konten → Instagram** mit dem passenden IG-Konto verbinden. Nötig, damit wir das Label „Bezahlte Partnerschaft“ per API setzen können.
- [ ] Profil, Bio, Impressum-Link wie bei TikTok.

### 3.3 YouTube (EN + DE)
- [ ] youtube.com mit einem Google-Konto → Profilbild → **Einstellungen → Kanal hinzufügen oder verwalten → Kanal erstellen**. Zweimal (EN, DE) – das sind Brand-Kanäle, beide unter deinem Google-Konto.
- [ ] Je Kanal: youtube.com/verify (Telefonnummer bestätigen).
- [ ] Kanalbild, Beschreibung, Impressum-Link unter Kanal anpassen → Basisinfo → Links.

---

## 4. Bis Dienstagabend: Posting-Dienst Zernio (D4) und Content Rewards

### 4.1 Zernio → `ZERNIO_API_KEY`
- [ ] zernio.com → Konto anlegen.
- [ ] Zwei **Profile** anlegen: „EN“ und „DE“.
- [ ] Im Profil EN: TikTok EN, Instagram EN, YouTube EN verbinden; im Profil DE die drei DE-Konten.
  - TikTok: wenn Zernio die Wahl bietet, die **TikTok-Business**-Verbindung nehmen (Posts gehen öffentlich raus).
  - Instagram: Verbindung **über Facebook Login** wählen (nicht „Instagram Login“).
  - YouTube: den richtigen Brand-Kanal auswählen.
- [ ] Ab Konto 3 kostet jedes Konto 6 $/Monat → Zahlungsmittel hinterlegen (6 Konten ≈ 24 $/Monat).
- [ ] **Settings → API Keys → Create** → `ZERNIO_API_KEY`.

### 4.2 Content Rewards (Kampagnen-Marktplatz)
Content Rewards ist ein eigener Marktplatz; Whop wickelt nur die Auszahlung ab.
- [ ] contentrewards.com → **Start earning** bzw. **Create Account** → mit E-Mail (6-stelliger Code) oder Google anmelden.
- [ ] Im Konto alle Social-Konten **verbinden und verifizieren** (TikTok, Instagram, YouTube). Nur hier verbundene Konten zählen, nicht die in den Whop-Einstellungen.
- [ ] Auszahlung erst später nötig: Whop-Konto, unter „Balances“ eine Auszahlungsmethode hinterlegen (Identitätsprüfung macht Whop).
- [ ] Discords beitreten: Content Rewards, Reach, Clipping. Benachrichtigungen für neue Kampagnen an lassen.
- [ ] `WHOP_USER_TOKEN` leer lassen – wir reichen per Telegram-Knopf ein.

**Einer Kampagne beitreten** (wenn eine Telegram-Meldung kommt):
1. Den Link in der Meldung öffnen (`contentrewards.com/c/campaigns/…`) → **Join Campaign**.
2. Danach werden Briefing, Regeln und Referenzmaterial sichtbar. Regeln stehen oft extern (z. B. reachclipping.com/<Name>, Passwort in der Beschreibung). Screenshot machen.
3. In Telegram **Beigetreten** tippen. Die Pipeline liest die Regeln selbst aus und schickt eine Zusammenfassung mit **Aktivieren**. Fehlt etwas, fragt sie nach – Antwort als Text oder Screenshot in Telegram.
4. Die Pipeline postet nur von Konten, die bei Content Rewards verifiziert sind, mit Werbekennzeichnung; du reichst den Post-Link binnen 30 Minuten ein (Erinnerung kommt per Telegram).

---

## 5. Recht und Formales (vor dem ersten Euro)
- [ ] **5.1 Gewerbe** online bei deiner Stadt anmelden; danach Fragebogen zur steuerlichen Erfassung (ELSTER), Kleinunternehmerregelung ankreuzen.
- [ ] **5.2 Impressum**: eine Seite mit Name, ladungsfähiger Anschrift, E-Mail. Ohne Privatadresse: Impressums-/Adressdienst (ca. 10–15 €/Monat). Link in jede Bio.
- [ ] **5.3 Arbeitgeber**: Arbeitsvertrag prüfen, ob Nebentätigkeit angezeigt/genehmigt werden muss.

---

## 6. Rückmeldung an Claude (in den Chat schreiben, nicht in die `.env`)

```
TikTok EN: @...      TikTok DE: @...
Instagram EN: @...   Instagram DE: @...
YouTube EN: @...     YouTube DE: @...
Zernio: alle 6 verbunden ja/nein
.env eingetragen: Telegram, Anthropic, Twitch, Groq, Kick, Zernio
```

## 7. Outreach (Gleis B, deutsche Streamer)
- [ ] Täglich um 10 Uhr kommen Karten in Telegram: Kanal, Link, wo du ihn erreichst, fertige Nachricht. Codeblock antippen → kopiert → beim Streamer einfügen und senden → „Angeschrieben“ tippen.
- [ ] Sobald das Impressum steht: Link in `config/config.yaml` bei `impressum_url` eintragen (erscheint dann im Gruß). Und `./clips twitch connect` ausführen, damit dein Twitch-Name in der Nachricht steht.
- [ ] Kommt ein „Ja“: Screenshot in Telegram schicken, Bildunterschrift `zusage twitch:<kanal>` → „Aktivieren“.
