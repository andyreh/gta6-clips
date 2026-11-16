# GTA-6-Streamer-Clips: Konzept, Marktlage, Recht, Wirtschaftlichkeit

Stand: Montag, 16.11.2026, abends. Release: Donnerstag, 19.11.2026, 00:00 Uhr deutscher Zeit (US-Ostküste: 06:00 Uhr deutscher Zeit) [Fakt, Q24].
Dieses Dokument erklärt das *Warum*. Das *Was und Wie* für die Umsetzung steht in `02_HANDOFF_CLAUDE_CODE.md`.

**Kennzeichnung:** [Fakt, Qn] = recherchiert, Quelle in Abschnitt 13 · [Schätzung] = hergeleitet · [Annahme] = von mir gesetzt, weil du es nicht vorgegeben hast oder es nicht prüfbar war.
**Hinweis:** Ich bin kein Anwalt und kein Steuerberater. Die Rechts- und Steuerteile sind eine fundierte Einordnung, keine Beratung.
**Zum Prompt:** Deine Datei endete mitten in Punkt 5.6 („Automatisches Compliance-Gate:"). Die fehlenden Teile (Compliance-Gate, Publishing, Analytics, Monetarisierung, Recht/Steuern, Kosten, Fahrplan) habe ich sinngemäß ergänzt.

---

## 1. Executive Summary

**Machbar? Technisch ja. Lohnend nur, wenn du das Geschäftsmodell umdrehst.**

Dein ursprünglicher Plan lautet sinngemäß: „fremde Streams automatisch clippen, auf eigenen Kanälen posten, an Plattform-Ausschüttungen verdienen". Der scheitert an drei voneinander unabhängigen Stellen:

1. **Plattform-Ausschüttungen fallen praktisch weg.** YouTube zählt Views nicht-originaler Shorts nicht für die Umsatzbeteiligung, und die Reused-Content-Regel gilt ausdrücklich auch dann, wenn du eine Erlaubnis des Urhebers hast [Fakt, Q3]. TikTok zahlt nur für originale Videos über 1 Minute ab 10.000 Followern [Fakt, Q17]. Snapchat verlangt 50.000 Follower plus Snap-Star-Status und Einladung [Fakt, Q18]. Instagram stuft Accounts, die überwiegend Fremdmaterial posten, aus den Empfehlungen aus; Untertitel, Rahmen oder Credit reichen ausdrücklich nicht als Eigenleistung [Fakt, Q16].
2. **Die Rechte-Whitelist ist zum Launch dünn.** Stand 4.–14.11. hat kein großer Streamer eine GTA-6-Launch-Clipping-Kampagne angekündigt; auf Content Rewards lief genau eine GTA-6-Kampagne, und die ist eine Musik-Promo mit selbst aufgenommenem Gameplay, keine Streamer-Kampagne [Fakt, Q9, Q12]. Kampagnen entstehen erfahrungsgemäß kurzfristig, also *in* der Launch-Woche [Annahme].
3. **Volle Automatisierung kollidiert mit Kampagnenregeln.** Typisch sind: Einreichung des Links binnen 30 Minuten nach dem Posten, menschliche Prüfung jedes Clips, Werbekennzeichnung, teils ausdrückliches Verbot von „AI-generated content" und Botting (z. B. Reach/Kai Cenat) [Fakt, Q11].

**Empfohlene Strategie: zwei Gleise auf einer Pipeline.**

- **Gleis A – Kampagnen-Clipping (Geld jetzt):** Die Pipeline überwacht Kampagnen-Listings, du trittst passenden Kampagnen bei (2 Minuten je Kampagne), die Pipeline clippt ausschließlich die im Briefing genannten Streams, postet mit Werbekennzeichnung und reicht den Link ein. Einnahme: Vergütung pro 1.000 Views (Median rund 1 $ je 1.000, Spanne 0,05–3 $) [Fakt, Q12].
- **Gleis B – DE-Nische mit direkter Erlaubnis (Asset-Aufbau):** Mittelgroße deutsche Streamer (ca. 300–5.000 Zuschauer), die kostenloses Clipping gern annehmen, per Vorlage anschreiben, Zustimmung dokumentieren, deutsche Kanäle aufbauen. Weniger Konkurrenz, saubere Rechte, später direkte Deals (Retainer, eigene Kampagnen) möglich.

**Erreichbarer Automatisierungsgrad:** rund 90 % im eingeschwungenen Betrieb, in den ersten 48 Stunden bewusst rund 80 % (Freigabe per Telegram-Knopf, bis das Compliance-Gate bewiesen hat, dass es zuverlässig ist). 95 % sind nur erreichbar, wenn sich die Link-Einreichung per Whop-API automatisieren lässt (offen, siehe 6.3) und du auf neue Kampagnen nicht reagierst. Nicht automatisierbar und auch nicht automatisieren sollten wir: Account-Erstellung, Kampagnenbeitritt, Bestätigung neuer Rechte-Einträge, Einsprüche.

**Plattform-Priorität:** 1. TikTok · 2. YouTube Shorts · 3. Instagram Reels · 4. Snapchat Spotlight (im MVP weglassen, Begründung in Abschnitt 5).

**Rechtliche Gesamteinschätzung:** Vertretbar *nur* mit dokumentierter Erlaubnis des Streamers und Werbekennzeichnung bei bezahlten Clips. Zitatrecht und Pastiche tragen reine Highlight-Clips nicht (Abschnitt 9). Rockstar duldet Gameplay-Clips, entfernt aber Spoiler/Cutscenes und schließt kommerzielle Nutzung aus seiner Erlaubnis aus – das Restrisiko bleibt [Fakt, Q1].

**Die 3 größten Risiken:**
1. **Kein Erlös trotz Views:** Kampagnen-Budgets sind klein und schnell leer, Pools haben Mindestschwellen (z. B. 350.000 freigegebene Views), Clips werden abgelehnt.
2. **Account-Sperren/Reichweiten-Drosselung** wegen Massen-Reuploads auf neuen Accounts, besonders bei Instagram und TikTok.
3. **Rechte-/ToS-Risiko beim Ingest:** Offiziell lassen sich Twitch-Streams und -VODs nicht herunterladen; die branchenüblichen Tools verstoßen gegen die Twitch-Nutzungsbedingungen (Abschnitt 6.2).

**Was bis Donnerstag stehen muss:** Gewerbe angemeldet bzw. beantragt, 6 Accounts von Hand angelegt und mit dem Posting-Dienst verbunden, Content-Rewards-Konto mit verbundenen Socials, Pipeline-MVP (Discovery → Live-Mitschnitt → Erkennung → Claude-Ranking → Schnitt → Gate → Telegram-Freigabe → Posting), mindestens 5 dokumentierte direkte Erlaubnisse deutscher Streamer *oder* mindestens eine beigetretene Kampagne. Ohne Rechte-Eintrag postet die Pipeline nichts – dann ist Donnerstag ein Testlauf, kein Startschuss.

**Ehrliche Erwartung für Monat 1:** eher zwei- bis niedrig dreistellig als vierstellig (Szenarien in Abschnitt 10). Der eigentliche Wert liegt in einer wiederverwendbaren Pipeline, Kanälen mit Reichweite und Streamer-Kontakten.

---

## 2. Markt & Streamer-Landschaft

### 2.1 Wer streamt GTA 6?

Praktisch alle großen Variety-Streamer [Annahme]. Belegt bzw. angekündigt: Kai Cenat will einen Marathon bis 100 % spielen [Fakt, Q12]; in Deutschland haben sich u. a. Papaplatte, Trymacs und MontanaBlack öffentlich als gehypt geäußert, Papaplatte will nach Release streamen; Gronkh will zum Launch 1–2 Wochen bewusst *nicht* streamen [Fakt, Q26]. Die reichweitenstärksten deutschen Twitch-Kanäle im November 2026 sind u. a. eliasn97, Papaplatte und MontanaBlack88 [Fakt, Q26]. Kein PC-Release, kein Online-Modus zum Start [Fakt, Q29] – alle spielen Konsole, alle spielen die Story. Das erhöht das Spoiler-Risiko jedes Clips.

### 2.2 Start-Whitelist (Stand 11.–16.11.2026)

Wichtig: Eine Kampagne erlaubt nur die Inhalte, Zeiträume und Plattformen, die sie nennt. Außerhalb davon entscheidet der Streamer und kann Clips entfernen lassen [Fakt, Q11].

| Streamer | Plattform | Erlaubnis-Art | Quelle | Status für GTA 6 |
|---|---|---|---|---|
| Kai Cenat | Twitch | Kampagne (Reach, Auszahlung über Content Rewards), 10.000-$-Pool nach View-Anteil | Q11 | **beobachten** – letzte Runde deckte nur Footage vom 21.–31.10. ab; Regeln: #KaiCenat, ≥ 50 % Publikum aus US/CA/UK/AU/NZ, ≥ 350.000 freigegebene Views für einen Pool-Anteil, Einreichung binnen 30 Min, kein Botting, keine „AI-generated content", keine Logos |
| N3on | Kick | eigenes Programm, 40–50 $ je 100.000 Views, kein öffentliches Listing (Discord) | Q11, Q28 | **beobachten/bewerben** |
| Lacy | Twitch | eigenes Programm auf Reach, 25.000-$-Pool | Q11 | beobachten |
| JasonTheWeen, Silky, Marlon, Braeden, JShock, Clix | Twitch | Pool-Kampagnen auf Content Rewards | Q11 | beobachten (GTA-6-Bezug nicht bestätigt) |
| IShowSpeed | YouTube | Marken-Kampagne (Expedia), 1 $/1.000 | Q11 | nur Briefing-Footage, nicht GTA-spezifisch |
| Lysium / Benji Ramos | GTA-RP (NoPixel V) | Kampagne 1,50 $/1.000, max. 150 $/Clip | Q12 | GTA V RP, nicht GTA 6 |
| „Kick Clipping" über die Agentur Clipping | Kick | bis 0,40 $/1.000, Mindestschwelle 100.000 Views | Q28 | beobachten |
| xQc, CaseOh, Fanum, Stable Ronaldo | Twitch/Kick | **keine** öffentliche Freigabe gefunden | Q11 | **gesperrt** |
| Adin Ross, Jynxzi | Kick/Twitch | Programme beendet | Q11 | **gesperrt** |
| eliasn97, Papaplatte, MontanaBlack88, Trymacs, Gronkh | Twitch | **keine** öffentliche Clipping-Freigabe gefunden | – | **gesperrt** bis direkte Zustimmung |
| Mittelgroße DE-Streamer | Twitch/Kick | direkte Zustimmung per Outreach | – | **aufzubauen (Gleis B)** |

Ehrliches Fazit: Am Montag vor dem Launch gibt es **keinen einzigen Eintrag mit Status „aktiv für GTA 6"**. Die Whitelist füllt sich über (a) Kampagnen, die in der Launch-Woche starten, und (b) deine Outreach-Zusagen. Deshalb ist das Kampagnen-Monitoring kein Nebenfeature, sondern der wichtigste Teil der Discovery.

### 2.3 Nachfrageverlauf [Schätzung]

- **Tag 1–3:** Maximum. Erste Reaktionen, Karte, Physik, erste Bugs. Jeder Clip ist neu, Suchvolumen explodiert.
- **Woche 1:** Marathons, 100-%-Runs, Easter Eggs, Detail-Vergleiche. Story-Spoiler werden zum Minenfeld.
- **Monat 1–3:** Abfall auf ein stabiles Niveau; es gewinnen Formate (Rankings, Vergleiche) statt Einzelmomente.
- **Zweite Welle:** Start des Online-Modus (kein Termin; Berichte deuten eher auf später) [Fakt, Q29] und RP-Server. Dritte Welle: PC-Release.

### 2.4 Welche Momente tragen?

Rangfolge [Annahme, gestützt auf Genre-Erfahrung und die Hook-Auswertung des Open-Source-Projekts in Q25]: (1) echte Reaktionen mit Schrei/Lachflash, (2) Physik- und Ragdoll-Fails, (3) NPC-Interaktionen und absurde Dialoge, (4) Polizei-Verfolgungen mit überraschendem Ende, (5) Easter Eggs/Details („Rockstar hat an alles gedacht"), (6) Bugs, (7) Rage. Laut der Auswertung in Q25 schlagen Hooks mit Zahlenversprechen und konkreten Fragen den Kanaldurchschnitt deutlich, vage Hooks nicht. Ein Clip, der auf einer Reaktion endet, sollte etwa 3 Sekunden darüber hinauslaufen [Fakt, Q12].

### 2.5 Konkurrenz

Hoch bis extrem. Einzelne Streamer beschäftigen Hunderte bis über tausend Clipper; ein Verzeichnis listet am 16.11. über 1.200 offene Kampagnen; Anbieter werben mit Millionen registrierter Clipper [Fakt, Q28]. Es existiert bereits ein Open-Source-Tool, das genau GTA-6-Streams live mitschneidet und automatisch 9:16-Clips rendert [Fakt, Q25]. Englische Clips großer US-Streamer sind ein roter Ozean.

**Womit gewinnt man?** In dieser Reihenfolge [Schätzung]: Tempo (Clip online, während der Moment noch läuft) → Hook-Qualität → Volumen → Sprache/Nische → Format.

**Ist Differenzierung im Vollautomatik-Setup nötig?** Für die Views einzelner Kampagnen-Clips kaum – dort entscheiden Tempo und Volumen, die Verteilung ist extrem kopflastig (wenige Clips tragen fast alles) [Fakt, Q12]. Für das *Überleben der Accounts* dagegen ja: Die Originalitätsregeln bewerten den Kanal als Ganzes. Deshalb variiert die Pipeline Layouts und Hooks und baut Formate, die echte Eigenleistung sind (Vergleiche mehrerer Streamer, deutsche Untertitel).

---

## 3. Rechte- & Quellenstrategie

### 3.1 Whitelist schnell aufbauen

1. **Kampagnen-Monitor (automatisch):** öffentliches Content-Rewards-Verzeichnis, Verzeichnisse wie clyper.io und streamclipping.ai alle 15–30 Minuten nach „GTA", „GTA 6", „GTA VI" und den Namen der Zielstreamer durchsuchen; Treffer per Telegram melden. Du trittst bei (manuell), bestätigst per Knopf, die Pipeline legt den Rechte-Eintrag mit den Kampagnenregeln an.
2. **Outreach (halbautomatisch):** Pipeline erzeugt aus der Twitch-/Kick-Kategorie „GTA VI" täglich eine Liste deutschsprachiger Kanäle mit 300–5.000 Zuschauern, du verschickst die Vorlage (Mail/DM/Discord) – das Versenden bleibt manuell, weil Massen-DMs gegen Plattformregeln verstoßen und unseriös wirken.
3. **Technische Freigabe als Zustimmung:** Der sauberste Weg bei direkter Erlaubnis: Der Streamer autorisiert deine Twitch-App per OAuth oder trägt deinen Twitch-Account als Editor ein. Dann darfst du Clips über die offizielle Schnittstelle erzeugen und herunterladen (Endpunkte „Create Clip", „Clip from VOD", „Get Clips Download"; letzterer nur mit Autorisierung des Broadcasters oder eines Editors) [Fakt, Q14]. Das ist zugleich ein dokumentierter, jederzeit widerrufbarer Nachweis.

### 3.2 Datenmodell

Vollständiges Schema im Handoff (Abschnitt 5). Kern: `streamers`, `permissions` (Art: `campaign` | `direct_written` | `direct_oauth` | `public_statement`; Nachweis-Datei/URL; Gültigkeit von/bis; erlaubte Zielplattformen; Sprachen; Credit-Pflicht; Pflicht-Hashtags; Kennzeichnungspflicht; verbotene Inhalte; Vergütung), `campaigns` (ID, Plattform, Rate/Pool, Mindest-/Höchstbetrag, Einreichungsfrist, Publikums-Geo, KI-Verbot ja/nein), `blocklist`.

### 3.3 Bedingungen automatisch umsetzen

Jede Permission wird zu einem maschinenlesbaren Regelsatz. Das Compliance-Gate prüft vor jedem Render und vor jedem Post: Eintrag vorhanden und gültig? Zielplattform erlaubt? Stream liegt im erlaubten Zeitfenster? Dann erzwingt der Renderer Credit-Overlay („@Streamer"), Pflicht-Hashtags, Link in der Beschreibung und – bei bezahlten Clips – den Hinweis „Werbung" in den ersten Sekunden plus das Plattform-Label. Grundsatz: **fail-closed** – fehlt irgendetwas, wird nicht gepostet.

---

## 4. Sprach- & Kanalstrategie

**Getrennte Kanäle pro Sprache: ja.** Gründe: Empfehlungsalgorithmen clustern Publikum nach Sprache; Kampagnen verlangen teils eine Publikumsherkunft (z. B. ≥ 50 % US/CA/UK/AU/NZ) oder eine Sprache [Fakt, Q11]; ein gesperrter Kanal reißt nicht alles mit. Nachteil: doppelter Einrichtungsaufwand, Reichweite verteilt sich.

**Übersetzung über Sprachgrenzen:** Englische Streamer mit deutschen Untertiteln sind ein echter Mehrwert für den DE-Kanal und zugleich eine Eigenleistung. Aber: nur mit Recht dazu. Kampagnen mit Geo-Vorgabe werden mit deutschen Zuschauern nicht erfüllt. Also: Kampagnen-Clips englischer Streamer → EN-Kanäle; deutsche Untertitel nur bei direkter Erlaubnis oder Kampagnen ohne Geo-/Sprachvorgabe. Kosten der Übersetzung mit Claude Haiku 5.5 (0,10 $/0,50 $ je Mio. Tokens [Fakt, Q22]): unter einem Cent pro Clip [Schätzung]. Qualität bei Slang gut, wenn der Prompt Kontext bekommt; übersetzte Untertitel als Phrasen einblenden, nicht Wort für Wort.

**Risiko, das du kennen musst:** Neue TikTok-Accounts aus Deutschland werden zunächst überwiegend deutschem Publikum ausgespielt [Annahme, verbreitete Erfahrung, nicht belegt]. Der EN-TikTok-Kanal kann deshalb an Geo-Vorgaben scheitern. YouTube Shorts und Reels sind hier durchlässiger.

**Empfehlung: 6 Accounts, 2 Marken.**

| Marke | TikTok | YouTube | Instagram |
|---|---|---|---|
| EN (Kampagnen) | ja | ja | ja |
| DE (Nische, direkte Erlaubnis) | ja | ja | ja |

Namensschema: neutral, ohne „Rockstar", ohne Streamer-Namen, ohne „official" – z. B. „Leonida Clips" (EN) / „Leonida Clips DE". Keine Rockstar-Logos im Profilbild.
Snapchat erst ab Woche 2 und nur, wenn die Pipeline stabil läuft.

**Warm-up:** Accounts von Hand am Smartphone anlegen (nicht automatisieren), Profil vollständig, Impressum-Link in die Bio, 1–2 Tage normal nutzen. Start mit 3 Posts pro Tag und Account, über eine Woche auf 6–8 steigern, mindestens 90 Minuten Abstand, zufällige Streuung [Annahme]. Bei Instagram bewusst weniger posten (Aggregator-Regel bewertet 30 Tage rollierend [Fakt, Q16]).

---

## 5. Plattform-Bewertung

| | TikTok | YouTube Shorts | Instagram Reels | Snapchat Spotlight |
|---|---|---|---|---|
| Reichweite für neue Accounts | hoch | mittel–hoch | mittel, bei Fremdmaterial gedrosselt | niedrig–mittel |
| Plattform-Erlös | nur > 1 Min, original, 10.000 Follower, 100.000 Views/30 Tage [Q17] | 1.000 Abos + 10 Mio. Shorts-Views/90 Tage; ca. 0,01–0,07 $/1.000; nicht-originale Shorts zählen nicht [Q27, Q3] | in DE kein laufendes Reels-Auszahlungsprogramm [Annahme] | 50.000 Follower, Snap Star, Einladung; ca. 0,10–0,30 $/1.000 [Q18] |
| Kampagnen zahlen dafür | fast immer | oft | oft | praktisch nie |
| Automatisches Posten | Offizielle API: ohne bestandenes Audit bleiben alle Posts privat [Fakt, Q4] → über Dienst mit auditierter App | Eigene API-Projekte ohne Audit: Uploads privat gesperrt; 100 Uploads/Tag [Fakt, Q5] → über Dienst mit auditierter App | Offizielle API für Business-/Creator-Accounts, 100 Posts/24 h, Paid-Partnership-Label per API setzbar (`is_paid_partnership`) [Fakt, Q6] | Offizielle Public-Profile-API nur für freigeschaltete Partner; Dienste wie Zernio/Ayrshare posten Spotlight [Fakt, Q7] |
| Sperr-Risiko | mittel–hoch | mittel | hoch (Reichweite) | niedrig |
| **Rang** | **1** | **2** | **3** | **4** |

**Zu den „bekannten Hinweisen":**

- **Rockstar-Richtlinie** (zuletzt aktualisiert 10.01.2025, gilt für alle Spiele): Gameplay-Clips erwünscht; entfernt werden Videos mit dem Ende, zusammengeschnittene Cutscenes/Story-Dialoge, große Story-Enthüllungen, isolierte Filmsequenzen, geleaktes Vorab-Material. Cutscenes innerhalb eines längeren Playthroughs sind in Ordnung – ein 30-Sekunden-Clip ist das gerade nicht. Die Richtlinie deckt ausdrücklich nur gelegentliche, nicht-kommerzielle Nutzung ab; Take-Two behält sich Löschungen jederzeit vor [Fakt, Q1]. Folge: Cutscene-/Story-Material grundsätzlich ausschließen; kommerzielles Restrisiko akzeptieren oder lassen.
- **YouTube, Update vom 4.9.2026:** Grafische Spielgewalt in den ersten 7 Sekunden schließt Werbung aus; für Sekunde 8–15 berichten Quellen teils eingeschränkte, teils volle Werbeeignung; nach 15 Sekunden gilt die breitere Eignung. Thumbnails und vom Creator hinzugefügte Elemente (Musik, Texte, Grafiken) werden eigenständig geprüft [Fakt, Q2]. Ob das eins zu eins für Shorts gilt, konnte ich nicht belegen [offen]. Die Pipeline behandelt es so, als gälte es: **keine grafische Gewalt in den ersten 15 Sekunden, hartes Verbot in den ersten 7, kein gewalttätiges Startbild.** Praktisch relevant wird das erst mit Monetarisierung; für Altersbeschränkungen und Reichweite hilft es sofort.
- **Originalität:** Automatisch erzeugbare Eigenleistung (Schnitt, Hook, Wort-für-Wort-Untertitel, Split-Layout, Zooms, Kontext-Einblendung, Übersetzung) reicht für Kampagnen und für normale Ausspielung, **nicht verlässlich** für YouTube-Partnerprogramm, TikTok Creator Rewards oder Instagram-Empfehlungen. Echte Aufwertung, die sich automatisieren lässt: Vergleichsformate („5 Streamer, dieselbe Mission"), Ranglisten mit Einordnungstext, deutsche Untertitel. KI-Sprecher erhöht das Risiko („mass-produced") und ist in manchen Kampagnen verboten → im MVP nicht.
- **Clipping-Markt:** siehe 2.2 und 6.3.
- **Auto-Posting:** siehe Tabelle. Konsequenz: **ein Posting-Dienst mit bereits auditierten Apps** für alle Plattformen. Empfehlung Zernio (früher Late): 2 Accounts gratis, Account 3–10 je 6 $/Monat, unbegrenzte Posts, Analytics inklusive, unterstützt TikTok, YouTube, Instagram, Snapchat [Fakt, Q8]. Alternativen: Ayrshare, bundle.social, Blotato, Postiz (selbst gehostet → eigene Audits nötig, scheidet aus).

---

## 6. Pipeline – Entscheidungen und Begründungen

Technische Spezifikation im Handoff. Hier nur die Abwägungen.

### 6.1 Discovery
Twitch Helix („Get Streams" nach Spiel-ID und Sprache), offizielle Kick-API (`api.kick.com/public/v1`, Livestreams nach Kategorie) [Fakt, Q15], Abgleich mit der Whitelist, Priorisierung nach Zuschauerzahl × Vergütung. 100 % automatisch. YouTube-Livestreams im MVP auslassen (siehe 6.2).

### 6.2 Ingest – der heikelste Punkt

| Weg | Qualität/Tempo | ToS/Recht |
|---|---|---|
| **A: Offizielle Twitch-Clip-Endpunkte** mit OAuth/Editor-Freigabe des Streamers | gut; Clip sofort als Datei, auch Hochformat | sauber [Fakt, Q14] – nur bei direkter Erlaubnis verfügbar |
| **B: Live-Mitschnitt mit streamlink** in einen Ringpuffer | beste Geschwindigkeit, volle Kontrolle | Verstoß gegen Twitch-/Kick-Nutzungsbedingungen (kein offizieller Download-Weg für Streams/VODs) [Fakt, Q14]; urheberrechtlich durch die Streamer-Erlaubnis gedeckt, plattformvertraglich nicht. Folge wäre eine Sperre von Account/IP, kein Urheberrechtsstreit [Einschätzung] |
| **C: VOD-Download mit yt-dlp** | langsam (nachträglich) | wie B; **bei YouTube zusätzlich heikel**: Ein deutsches Gericht hat das Umgehen von YouTubes Verschleierung als Umgehung technischer Schutzmaßnahmen gewertet (§ 95a UrhG) [aus dem Gedächtnis: LG Hamburg 2023, youtube-dl/Uberspace – bitte prüfen] |

**Empfehlung:** Gleis B (direkte Erlaubnis) ausschließlich über Weg A. Gleis A (Kampagnen) realistisch nur über Weg B – so arbeitet die gesamte Branche, es bleibt aber ein Regelverstoß gegenüber der Plattform. **Das ist deine Entscheidung (D2 im Handoff).** Voreinstellung im Code: Weg B aus. YouTube-Streams werden nicht mitgeschnitten.

Speicher: 1080p60 ≈ 3 GB je Stunde und Stream [Schätzung]. Ringpuffer 3 Stunden, maximal 6 parallele Streams ≈ 55 GB. Rohmaterial wird nach 3 Stunden, gerenderte Clips nach 14 Tagen gelöscht.

### 6.3 Kampagnen-Einreichung
Standardweg: Clip posten, Link im Content-Rewards-Dashboard einreichen, häufig binnen 30 Minuten [Fakt, Q9, Q11]. Whop dokumentiert eine Entwickler-Schnittstelle für „Bounties" (`POST /bounty_submissions` mit Bounty-ID und Link, nur mit Nutzer-Zugangsdaten; als Zieltyp ist „clipping" vorgesehen) [Fakt, Q13]. Ob normale Content-Rewards-Kampagnen darüber erreichbar sind, ist **nicht belegt**. Plan: Opus prüft das als erstes; Rückfallebene ist eine Telegram-Nachricht mit fertigem Link und Ein-Tipp-Sprung zur Einreichungsseite (10 Sekunden je Clip). Browser-Automatisierung des Dashboards wäre technisch möglich, verletzt aber voraussichtlich die Nutzungsbedingungen und gefährdet die Auszahlung → nicht bauen.
Gebühren: je nach Quelle 7–10 % (8 % für verifizierte Konten) [Fakt, widersprüchlich: Q9, Q10].

### 6.4 Highlight-Erkennung
Mehrere billige Signale zuerst, das teure Modell zuletzt: (1) von Zuschauern erstellte Clips (Twitch „Get Clips": Zeitpunkt, Views – nur Metadaten, offiziell), (2) Chat-Geschwindigkeit und Emote-Spitzen, (3) Lautstärke-Spitzen/Lachen/Schreien, (4) Transkript-Schlüsselwörter. Erst die Top-Kandidaten bekommen Transkription und Claude. So bleiben die Kosten bei wenigen Cent je veröffentlichtem Clip.

### 6.5 Claude als Chefredakteur
Zweistufig: Haiku 5.5 sortiert anhand von Transkript und Signalen grob vor; Sonnet 5.5 bewertet die besten Kandidaten mit 4–6 Standbildern (Cutscene? Gewalt in den ersten Sekunden? Facecam-Position?) und liefert Schnittpunkte, Hook, Titel, Beschreibung, Hashtags. Vollständiger System-Prompt und JSON-Schema im Handoff (Abschnitt 7).

### 6.6 Schnitt: bauen statt kaufen
FFmpeg + ASS-Untertitel (libass) für Wort-für-Wort-Captions. Gründe: 0 € laufend, volle Kontrolle über Variation (wichtig gegen „sieht aus wie Massenware"), keine fremden Wasserzeichen (TikTok stuft Clips mit fremden Wasserzeichen zurück [Fakt, Q12]). Schnitt-APIs (OpusClip, Vizard, Klap, Submagic) kosten typischerweise zweistellig bis dreistellig im Monat [Schätzung, nicht einzeln geprüft] und erzeugen austauschbare Optik.
**Abkürzung prüfen:** Das Open-Source-Projekt aus Q25 (Live-Mitschnitt in 30-Minuten-Blöcken, sekundengenaue Bewertung, FFmpeg-Render, Hook-Prüfung; Lizenz AGPL-3.0) kann als Basis oder Vorlage dienen. Für rein private Nutzung ist AGPL unproblematisch; wer es verändert weitergibt oder als Dienst anbietet, muss den Quelltext offenlegen. Opus soll das in 30 Minuten bewerten.

### 6.7 Compliance-Gate (von mir ergänzt)
Automatische Prüfkette vor jedem Post, fail-closed:
1. Rechte-Eintrag gültig (Streamer, Zeitraum, Plattform, Sprache).
2. Kein Leak: Aufnahmezeitpunkt nach dem Release.
3. **Cutscene/Story:** Heuristik (schwarze Balken, fehlendes HUD/Minimap, keine Eingabereaktion) + Claude-Bildprüfung + Transkript (Story-Dialog zwischen Hauptfiguren). Im Zweifel ablehnen. In Woche 1 zusätzlich: Missions-Enden und Enthüllungen generell raus.
4. Grafische Gewalt in den ersten 15 Sekunden bzw. im Startbild → anderen Einstieg wählen oder ablehnen.
5. **Lizenzmusik:** GTA-Radiosender spielen lizenzierte Musik; das löst auf YouTube Rechteansprüche aus [Annahme, bekanntes Muster]. Musik-Wahrscheinlichkeit messen; bei laufendem Radio ablehnen oder Passage stumm schalten.
6. Sexuelle Inhalte (Stripclub-Szenen), Hassrede/Beleidigungen im Transkript, Minderjährige, erkennbare Dritte, Chat-Nutzernamen im Bild.
7. Kampagnenregeln: Pflicht-Hashtags, Credit, Kennzeichnung, Länge, „nicht negativ darstellen".
8. Duplikat-Prüfung (gleicher Moment schon gepostet?).
9. Unsichere Fälle → Telegram mit Vorschau und zwei Knöpfen.

### 6.8 Publishing, Analytics, Lernschleife (von mir ergänzt)
Posting über den Dienst, plattformspezifische Varianten (Länge, Beschriftung, Sicherheitszonen). Analytics alle paar Stunden abrufen; pro Clip Views nach 1 h/6 h/24 h speichern; daraus wöchentlich die Gewichte der Signale und die Hook-Muster nachjustieren. Clips, die nachträglich gesperrt oder beanstandet werden, landen samt Grund in einer Negativliste für den Prompt.

### 6.9 Automatisierungsgrad je Schritt

| Schritt | Automatisiert | Manuell bleibt |
|---|---|---|
| Accounts, API-Schlüssel, OAuth | 0 % | einmalig 4–6 Stunden |
| Kampagnen finden | 100 % | – |
| Kampagne beitreten, Rechte-Eintrag bestätigen | 0 % | je 2–3 Minuten; rechtlich bewusst menschlich |
| Outreach DE-Streamer | 70 % (Liste, Vorlage) | Absenden, Antworten |
| Discovery, Ingest, Erkennung, Ranking, Schnitt | 100 % | – |
| Compliance-Gate | ca. 95 % | Zweifelsfälle per Knopf |
| Posting | 100 % | – |
| Link-Einreichung | 100 % mit API, sonst Ein-Tipp | 10 Sekunden je Clip |
| Analytics, Lernschleife | 100 % | – |
| Einsprüche, Sperren, Support | 0 % | nach Anfall |

Laufender Aufwand [Schätzung]: 10–20 Minuten am Tag, in der Launch-Woche eher 30–45.

---

## 7. Was ich ergänzt habe, woran du nicht gedacht hast

- **Lizenzmusik aus dem GTA-Radio** als häufigster automatischer Sperrgrund.
- **Nebentätigkeit:** Als Angestellter prüfen, ob dein Arbeitsvertrag eine Anzeige oder Genehmigung verlangt – vor dem ersten Euro.
- **Impressumspflicht** für geschäftsmäßige Kanäle (§ 5 DDG, § 18 MStV) [Fakt, Q20]. Deine Privatadresse wird damit öffentlich, außer du nutzt einen Impressums-/Adressdienst (ca. 10–15 €/Monat [Schätzung]).
- **Jugendschutz:** GTA 6 ist ein Erwachsenentitel; besonders drastische Clips können Altersbeschränkungen auslösen und die Reichweite beenden.
- **Reverse-Charge:** Auch als Kleinunternehmer schuldest du Umsatzsteuer auf eingekaufte Auslandsleistungen (Posting-Dienst, API-Kosten) [Fakt, Q21].
- **Regeländerung YouTube 2027:** Für neue Kanäle wird über eine Anhebung der Shorts-Schwelle auf 20 Mio. Views berichtet [eine Sekundärquelle, Q27 – nicht verifiziert].
- **Viewer-Chat im Bild** (Nutzernamen) per Layout wegschneiden.
- **Notbremse:** ein Telegram-Befehl, der sofort alle Posts stoppt.

---

## 8. Kosten (Budget 200 € für Setup + Monat 1)

| Posten | Monat 1 | Danach/Monat | Basis |
|---|---|---|---|
| Posting-Dienst, 6 Accounts (2 gratis + 4 × 6 $) | ca. 22 € | ca. 22 € | [Fakt, Q8] |
| Server (4 Kerne, 8 GB, 160 GB) oder eigener Rechner | 0–20 € | 0–20 € | [Schätzung] |
| Claude-API (Haiku-Vorfilter, Sonnet für ca. 40 Kandidaten/Tag à ca. 2 Cent) | 25–40 € | 15–30 € | [Schätzung aus Q22] |
| Transkription (Groq Whisper Turbo 0,04 $/Stunde, nur Kandidatenfenster) oder lokal | 0–8 € | 0–5 € | [Fakt, Q23] |
| Gewerbeanmeldung | 20–60 € einmalig | – | [Schätzung, je Kommune] |
| Impressums-/Adressdienst (optional) | 0–15 € | 0–15 € | [Schätzung] |
| Reserve | 20 € | – | |
| **Summe** | **ca. 90–185 €** | **ca. 40–90 €** | |

Passt ins Budget, wenn du auf deinem eigenen Rechner startest oder den kleinen Server nimmst. Kein Geld für Schnitt-Abos, Proxys, gekaufte Accounts oder gekaufte Views (Letzteres führt bei Kampagnen zum dauerhaften Ausschluss [Fakt, Q9]).

---

## 9. Recht & Steuern (Einordnung)

**Drei Rechte-Ebenen in jedem Clip:**
1. **Spiel (Take-Two/Rockstar):** geduldet nach Richtlinie, aber nur nicht-kommerziell zugesichert; Spoiler/Cutscenes werden entfernt [Fakt, Q1].
2. **Streamer:** eigene Darbietung, Bild, Stimme, Kommentar → Erlaubnis nötig. Das löst die Whitelist.
3. **Dritte:** Musik im Stream, Gäste, Chat-Nutzer.

**Schranken helfen nicht:** Das Zitatrecht verlangt einen eigenen Beitrag, den das Zitat belegt – ein Highlight-Clip ist selbst der Inhalt [Einschätzung]. Die Pastiche-Schranke (§ 51a UrhG) ist nach EuGH (14.04.2026, C-590/23) und BGH (03.09.2026, I ZR 74/22) kein Auffangtatbestand: Nötig sind Anlehnung an das Original, wahrnehmbare Unterschiede und ein erkennbarer künstlerischer oder kreativer Dialog damit [Fakt, Q19]. Untertitel und Zoom sind das eher nicht.

**Werbekennzeichnung:** Wer pro View bezahlt wird, veröffentlicht kommerzielle Kommunikation. Nach dem Leitfaden der Medienanstalten gehört bei Videos „Werbung" oder „Anzeige" gut lesbar an den Anfang; zusätzlich das Kennzeichnungswerkzeug der Plattform [Fakt, Q20]. Die Kampagnen verlangen es ebenfalls. Clips aus Gleis B ohne Gegenleistung brauchen keine Kennzeichnung.

**Gewerbe & Steuern:** Gewinnerzielungsabsicht → Gewerbeanmeldung und Fragebogen zur steuerlichen Erfassung. Kleinunternehmerregelung 2026: Vorjahresumsatz ≤ 25.000 €, laufendes Jahr ≤ 100.000 € [Fakt, Q21]. Einnahmen in die Einkommensteuererklärung (EÜR). Auszahlungen von US-Plattformen und Reverse-Charge-Einkäufe sind fehleranfällig → eine Stunde Steuerberatung lohnt sich, sobald Geld fließt.

**Plattformverträge:** Mitschnitt-Tools (6.2) und jede Form von Dashboard-Automatisierung sind das eigentliche Vertragsrisiko.

---

## 10. Wirtschaftlichkeit – Szenarien für Monat 1 [Schätzung]

Annahmen: 6 Accounts, ansteigend auf 6–8 Posts/Tag ≈ 1.000–1.300 Posts; Plattform-Ausschüttung 0 € (nicht qualifiziert); Erlös nur aus Kampagnen; effektiver Satz nach Gebühren, Deckelungen und Ablehnungen 0,30–0,70 $ je 1.000 *bezahlter* Views; nur ein Teil der Views ist kampagnenfähig.

| Szenario | Views gesamt | davon bezahlt | Erlös | Ergebnis nach Kosten |
|---|---|---|---|---|
| Pessimistisch (keine passende Kampagne, neue Accounts ohne Zündung) | 0,2–0,5 Mio. | 0–10 % | 0–30 € | **−90 bis −180 €** |
| Realistisch (1–2 Kampagnen, einzelne Clips > 100.000) | 2–5 Mio. | 20–35 % | 120–700 € | **−50 bis +550 €** |
| Optimistisch (frühe Kampagne eines großen Streamers, mehrere virale Clips) | 15–30 Mio. | 35–50 % | 1.500–6.000 € | **+1.300 bis +5.800 €** |

Zur Einordnung: Selbst mit YouTube-Partnerstatus brächten 10 Mio. Shorts-Views nur rund 100–700 $ [Fakt, Q27]. Das Geld liegt bei den Kampagnen, nicht bei den Plattformen.

**Ist das wirtschaftlich unsinnig?** Als reines Monat-1-Geschäft: knapp. Als Einstieg in ein Geschäft mit Hebel (Pipeline als Dienstleistung für Streamer, die für Clipping zahlen – Agenturen nehmen dafür vierstellige Monatsbeträge [Fakt, Q28]) deutlich interessanter. Gleis B ist genau dafür die Vorarbeit.

---

## 11. Fahrplan

**Heute (Mo, 16.11.) – du, ca. 3 Stunden:** Entscheidungen D1–D6 treffen (Handoff, Abschnitt 2) · Gewerbeanmeldung online anstoßen · Accounts von Hand anlegen: 2 × TikTok, 2 × Instagram (Business/Creator), 2 × YouTube-Kanal · Konten: Zernio, Whop/Content Rewards (Socials verbinden), Anthropic-API, Twitch-Entwickler-App, Kick-Entwickler-App, Groq, Telegram-Bot · Claude-Code-Session mit Opus starten.

**Di, 17.11.:** Opus baut Fundament, Rechte-Register, Kampagnen-Monitor, Discovery, Ingest. Du: Outreach an 30 deutsche Streamer, Discords von Reach/Clipping/Content Rewards beitreten.

**Mi, 18.11.:** Erkennung, Chefredakteur, Renderer, Gate, Posting. Trockenlauf Ende-zu-Ende mit Material eines Streamers, der zugestimmt hat (oder einer bereits offenen Nicht-GTA-Kampagne), privat/ungelistet posten, dann 2–3 echte Posts je Account.

**Do, 19.11., 00:00 Uhr:** Deutsche Streams starten; 06:00 Uhr US-Ostküste. Betrieb im Freigabe-Modus (Telegram-Knopf je Clip).

**Fr–So:** Wenn < 5 % der Freigaben abgelehnt werden: auf Automatik umstellen. Kampagnen-Treffer sofort bearbeiten.

**Woche 2–4:** Vergleichsformate, deutsche Untertitel für freigegebene EN-Streamer, Lernschleife, ggf. Snapchat. Entscheidung nach 30 Tagen anhand der Zahlen: weiter, auf Dienstleistung für Streamer drehen oder beenden.

---

## 12. Abbruchkriterien

- Nach 14 Tagen keine einzige Kampagne mit GTA-6-Streamer-Footage beigetreten **und** weniger als 5 direkte Erlaubnisse → Gleis A pausieren, nur Gleis B.
- Zwei Account-Sperren in einer Woche → Volumen halbieren, Ursache klären, bevor es weitergeht.
- Abmahnung oder Löschaufforderung eines Streamers → Streamer sofort auf die Sperrliste, alle Clips löschen, Nachweis prüfen.

---

## 13. Quellen

- Q1 Rockstar Games: Policy on posting copyrighted Rockstar Games material – https://support.rockstargames.com/articles/200153756/rockstar-games-video-policy
- Q2 YouTube: Gaming and monetization – https://support.google.com/youtube/answer/10291745 · Dexerto zum Update – https://www.dexerto.com/gta/youtube-updates-gaming-violence-monetization-rules-ahead-of-gta-6-launch-3405945/ · Outlook Respawn – https://respawn.outlookindia.com/gaming/gaming-news/youtube-updates-gaming-violence-ad-rules-ahead-of-gta-6
- Q3 YouTube: Channel monetization policies (reused/inauthentic content) – https://support.google.com/youtube/answer/1311392 · Shorts-Originalität – https://www.builtbyfoundry.io/blog/youtube-shorts-original-content-2026-3-places-it-counts
- Q4 TikTok: Content Sharing Guidelines – https://developers.tiktok.com/doc/content-sharing-guidelines · Direct Post – https://developers.tiktok.com/doc/content-posting-api-reference-direct-post
- Q5 YouTube Data API, Videos: insert – https://developers.google.com/youtube/v3/docs/videos/insert
- Q6 Instagram Content Publishing – https://developers.facebook.com/documentation/instagram-platform/content-publishing · Changelog – https://developers.facebook.com/documentation/instagram-platform/changelog
- Q7 Snap Public Profile API – https://developers.snap.com/api/marketing-api/Public-Profile-API/Introduction · Ayrshare – https://www.ayrshare.com/complete-guide-to-snapchat-api-integration/ · Zernio – https://zernio.com/snapchat-api
- Q8 Zernio Pricing – https://zernio.com/pricing
- Q9 Content Rewards: GTA 6 Clipping – https://contentrewards.com/articles/gta-6-clipping · FAQ – https://contentrewards.com/faqs
- Q10 RUCKUS – https://gta6clipping.com/
- Q11 Clyper: Clipping-Programme – https://www.clyper.io/clipping-programs · Kai Cenat – https://www.clyper.io/clipping-programs/kai-cenat
- Q12 StoryCut: GTA 6 Clipping – https://www.storycut.com/blog/gta-6-clipping
- Q13 Whop Developer Docs, Bounties – https://docs.whop.com/developer/bounties/run-a-bounty-program.md
- Q14 Twitch: Get Clips Download – https://discuss.dev.twitch.com/t/get-clips-download-twitch-api-endpoint-now-available-in-open-beta/64334 · Clip from VOD – https://discuss.dev.twitch.com/t/introducing-clip-api-improvements-and-clip-from-vod-in-open-beta/64492 · Changelog – https://dev.twitch.tv/docs/change-log/
- Q15 Kick Public API – https://docs.kick.com/
- Q16 Instagram/Aggregatoren – https://techcrunch.com/2026/04/30/instagram-restricts-reach-of-content-aggregators-in-new-crackdown/
- Q17 TikTok Creator Rewards (Sekundärquellen) – https://postfa.st/blog/tiktok-monetization-requirements · https://www.lilachbullock.com/tiktok-pay-per-1000-views-germany/
- Q18 Snapchat Monetization Program – https://help.snapchat.com/hc/en-us/articles/14669003687444-About-Snapchat-s-Monetization-Program · https://www.socialcrawl.dev/data/how-many-followers-on-snapchat-to-get-paid
- Q19 EuGH C-590/23 – https://www.lto.de/recht/hintergruende/h/eugh-c59023-metall-auf-metall-kraftwerk-pelham-pastiche-dialog · BGH I ZR 74/22 – https://www.beck-aktuell.de/heute-im-recht/rechtsprechung/bgh-izr7422-metall-auf-metall-kraftwerk-urheberstreit-pelham-urteil-bgh-2026-09-03
- Q20 Medienanstalten: Leitfaden Werbekennzeichnung bei Online-Medien – https://www.die-medienanstalten.de/service/merkblaetter-und-leitfaeden/leitfaden-werbekennzeichnung-bei-online-medien/
- Q21 Kleinunternehmerregelung – https://www.lexware.de/wissen/buchhaltung-finanzen/kleinunternehmerregelung/ · https://sevdesk.de/lexikon/kleinunternehmerregelung/
- Q22 Claude-Preise – https://platform.claude.com/docs/en/about-claude/pricing
- Q23 Groq-Preise – https://www.cloudzero.com/blog/groq-pricing/
- Q24 Startzeiten – https://www.netzwelt.de/news/258329-gta-6-uhrzeit-start-xbox-ps5-bekanntxbox-spieler-frueher-starten.html
- Q25 Open-Source-Clipper – https://github.com/R3LAMP4GO/clipping-gta-6
- Q26 DE-Streamer – https://twitchtracker.com/channels/ranking/german · https://mein-mmo.de/gta-6-release-ohne-gronkh-auf-twitch/ · https://earlygame.com/de/news/entertainment/ich-habe-so-bock-das-zu-zocken-papaplatte-reagiert-auf-gta-6
- Q27 Shorts-Monetarisierung – https://vidiq.com/blog/post/youtube-shorts-monetization/ · https://air.io/en/monetization/comparing-shorts-monetization-to-tiktok-creator-rewards
- Q28 Clipping-Markt – https://luminaclippers.com/blog/clipping-streamers · https://findclout.com/blog/kick-clipping-program · https://viral.app/blog/guides/clipping-campaigns · https://streamclipping.ai/
- Q29 Kein Online-Modus zum Start – https://www.pcgames.de/GTA-6-Spiel-55239/News/Online-Modus-erst-2027-1554307/
