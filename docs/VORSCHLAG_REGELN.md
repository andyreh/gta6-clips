# Vorschlag: Regeln lockern für mehr Volumen

Stand 18.11.2026, mittags. **Punkte 1–6 umgesetzt** (Andy: „nach deiner Empfehlung direkt umsetzen“), Punkt 7 nicht. Details in `docs/DECISIONS.md` → „Regeln gelockert“.

## Kurzfassung

| # | Vorschlag | Mehr Volumen | Risiko | Empfehlung |
|---|-----------|--------------|--------|------------|
| 1 | Öffentliche Clip-Erlaubnis zählt als Zusage | hoch | gering | **ja** |
| 2 | Mehr Kampagnen, auch ohne GTA | hoch | gering | **ja** |
| 3 | Kampagnen-Clips ohne Freigabe posten (Auto-Modus) | mittel | gering | **ja**, nach den ersten 10 guten Clips |
| 4 | Mehr Posts pro Tag (Abstand 30 min erledigt, Anlauf 3 → 5/Tag offen) | mittel | gering bis mittel | **ja**, stufenweise |
| 5 | Redaktions-Schwelle 70 → 60 für Kampagnen | mittel | Qualität sinkt | läuft als Test |
| 6 | Werbekennzeichnung über Plattform-Schalter statt Textpräfix | – | gering | **ja** |
| 7 | Posten ohne Zusage, Löschen auf Beschwerde | sehr hoch | **hoch** | nein (siehe unten) |

## 1. Öffentliche Clip-Erlaubnis zählt als Zusage

Viele Streamer schreiben in ihr Twitch-Panel, ihre Bio oder ihre Discord-Regeln „Clips erlaubt“, „feel free to clip“
oder haben ein eigenes Clipper-Programm. Das ist eine Erlaubnis, nur nicht an dich persönlich.

- Die Discovery liest die Panels ohnehin. Ich ergänze eine Erkennung solcher Sätze, speichere einen Screenshot als
  Beleg und lege einen neuen Erlaubnistyp `public_policy` an.
- Du bestätigst jeden Fund wie bisher mit einem Knopf in Telegram (fail-closed bleibt).
- Grenzen der Erlaubnis werden übernommen (z. B. „nur mit Credit“, „nicht auf YouTube“).

## 2. Mehr Kampagnen

Kampagnen sind bezahlt und rechtlich sauber (Footage kommt vom Rechteinhaber). Content Rewards, Clyper und
ähnliche Börsen haben laufend neue. Die Pipeline beobachtet zwei Börsen; ich kann weitere anbinden, solange sie eine
öffentliche Kampagnenliste haben (keine Dashboard-Automatisierung). Der Transkript-Scan sorgt dafür, dass auch
Footage ohne Chat gute Kandidaten liefert.

## 3. Auto-Modus für Kampagnen

Heute läuft alles über deine Freigabe in Telegram. Vorschlag: Sobald du 10 Kampagnen-Clips freigegeben hast, ohne
dass einer abgelehnt wurde, gehen Kampagnen-Clips nach bestandenem Gate automatisch raus. Du bekommst weiter jeden
Clip als Info und kannst ihn mit einem Knopf löschen. Für Zusagen von Streamern bleibt die Freigabe vorerst.

## 4. Mehr Posts pro Tag

Heute: 7 Tage Anlauf mit 3 Posts/Tag, danach höchstens 8, Instagram höchstens 4, 90 Minuten Abstand.

- Vorschlag: TikTok nach dem Anlauf bis 12/Tag, 60 Minuten Abstand; YouTube Shorts bis 8/Tag; Instagram bleibt bei 4
  (Instagram drosselt Reichweite bei vielen Reels pro Tag spürbar).
- Neue Konten nicht sofort hochfahren: Plattformen werten plötzliche Spitzen als Spam-Signal.

## 5. Redaktions-Schwelle

Der Chefredakteur lässt nur Clips ab 70 Punkten durch. Bei Kampagnen zählt jeder View, auch mittelmäßige Clips
verdienen. Vorschlag: für Kampagnen 60 testen, für eigene Kanäle bei 70 bleiben, nach einer Woche anhand der Views
entscheiden.

## 6. Werbekennzeichnung

Bezahlte Clips (Kampagnen) **müssen** als Werbung erkennbar sein (UWG § 5a, Medienstaatsvertrag § 22, Plattformregeln).
Was sich lockern lässt, ist die Form:

- Heute: Beschreibung beginnt mit „Werbung | “.
- Vorschlag: Stattdessen den Plattform-Schalter nutzen (TikTok „Inhalte mit Markenbezug“, Instagram „Bezahlte
  Partnerschaft“, YouTube „Enthält bezahlte Werbung“). Die Plattform zeigt dann selbst den Hinweis, der Text bleibt
  sauber. Wo der Schalter fehlt oder nicht gesetzt werden kann, bleibt das Textpräfix.
- Unbezahlte Clips (Zusagen von Streamern) brauchen keine Kennzeichnung – das ist schon heute so.

Komplett ohne Kennzeichnung geht nicht: Abmahnungen von Wettbewerbsverbänden sind bei Influencer-Werbung häufig,
und die Plattformen sperren Konten bei verdeckter Werbung.

## 7. Posten ohne Zusage („erst posten, auf Beschwerde löschen“)

Das bringt am meisten Volumen, ist aber das größte Risiko. Damit du es abwägen kannst:

- **Rechtslage:** Ein Stream-Ausschnitt ist urheberrechtlich geschützt (Streamer, dazu Rechte am Spiel). Deutschland
  kennt kein „Fair Use“; das Zitatrecht deckt reine Highlight-Clips nicht. Ohne Erlaubnis ist das eine Verletzung,
  auch mit Credit.
- **Was realistisch passiert:** Meist nichts oder eine Löschbitte. Aber: Agenturen großer deutscher Streamer
  (z. B. die Managements aus den Mails) mahnen ab. Eine Abmahnung kostet schnell 1.000–3.000 €. Dazu Plattform-
  Strikes: drei Urheberrechts-Strikes auf YouTube oder wiederholte Meldungen auf TikTok/Instagram = Konto weg.
- **Impressum:** Für geschäftliche Kanäle in Deutschland ist ein Impressum Pflicht. Ohne Impressum ist jede
  Abmahnung leichter, und Kampagnen-Einnahmen machen die Kanäle geschäftlich.
- **Folge für die Pipeline:** Auch die Kampagnen-Einnahmen hängen an den Konten. Ein gesperrtes Konto trifft alles.

Wenn du es trotzdem testen willst, wäre die vorsichtigste Form:
- nur englische Kanäle und nur Streamer, die Clips von Fremden erkennbar dulden (viele fremde Clip-Kanäle, keine
  Beschwerden sichtbar),
- nie Streamer, die angeschrieben wurden und „Nein“ gesagt haben, und nie solche mit Management-Kontakt,
- Löschen innerhalb einer Stunde nach Beschwerde (Telegram-Knopf), Strike-Zähler mit automatischem Stopp beim
  ersten Strike.

Meine Empfehlung bleibt: Punkte 1 bis 6 umsetzen. Die bringen deutlich mehr Volumen, ohne die Konten zu gefährden.
Die Entscheidung über Punkt 7 liegt bei dir; die harte Regel in CLAUDE.md ändere ich nur auf deine ausdrückliche
Anweisung.
