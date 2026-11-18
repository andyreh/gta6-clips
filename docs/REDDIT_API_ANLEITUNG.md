# Reddit-API: So kommst du an den Zugang

Stand 18.11.2026. Reddits eigene Hilfeseiten konnte Claude nicht laden (403), die Schritte stammen aus
Drittquellen (Links unten). Vor dem Antrag die offiziellen Seiten selbst kurz prüfen.

## Was sich geändert hat
- Seit November 2025 gibt es keinen Selbstbedienungs-Zugang mehr. Wer Reddit-Daten per API lesen will, braucht
  eine Freigabe nach der **Responsible Builder Policy**. Bestehende Zugänge laufen weiter, neue nur auf Antrag.
- Kommerzielle Nutzung braucht laut Berichten eine eigene Vereinbarung mit Reddit. Unser Kanal verdient über
  Kampagnen Geld, das sollte im Antrag ehrlich stehen.
- Einige Blogs schreiben, neue Anträge würden seit 31.10.2026 nicht mehr angenommen. Offiziell bestätigt ist das
  nicht. Bietet das Formular den Antragstyp nicht mehr an, ist der Weg zu.

## Schritte
1. **Regeln lesen:** Responsible Builder Policy (support.reddithelp.com, Suche „Responsible Builder Policy“) und
   die Data API Terms (redditinc.com/policies/data-api-terms).
2. **Konto vorbereiten:** u/leonida_clips mit bestätigter E-Mail (leonidas.clips96). Zwei-Faktor-Anmeldung
   einschalten, sie ist laut Reddit-Konto gerade aus.
3. **Antrag stellen:** Im Reddit-Hilfe-Center „Submit a request“ öffnen, als Art „Data Access Request“ (bzw.
   „API access“) wählen, Rolle **Developer**. Laut Quelle ist dafür kein Login nötig.
4. **Antrag ausfüllen** (englisch, kurz und ehrlich). Vorschlag:
   > Read-only trend monitor for a small GTA 6 fan channel (Leonida Clips). The app reads top/hot listings of
   > r/GTA6, r/GTA, r/GTAV and r/gtaonline every 30–60 minutes (under 200 requests per day) to see which topics
   > are trending. We do not repost, download or redistribute posts, images or videos, do not train AI models
   > on Reddit data and delete fetched data after 7 days. The channel earns small amounts from clipping
   > campaigns, so the use may count as commercial. Source code is private and can be shared on request.
   > Contact: leonidas.clips96@gmail.com
5. **Warten:** Laut Berichten dauert das Tage bis Wochen, viele Anträge werden abgelehnt.
6. **Nach der Zusage:** reddit.com/prefs/apps → „create another app“ → Typ **script**, Redirect-URI
   `http://localhost:8080`. Die Client-ID steht unter dem App-Namen, dazu das Secret. Beides trägst du selbst in
   `.env` ein (`REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`), nie in den Chat. Danach baut Claude Reddit als zweite
   Quelle in den Themenradar ein.

## Was wir mit Reddit machen (und was nicht)
- Ja: Themen erkennen (was diskutiert wird), daraus eigene Grafiken und Karussells.
- Nein: Clips, Bilder oder Screenshots anderer Nutzer reposten. Die gehören den Nutzern; dafür bräuchten wir je
  Beitrag die Zusage des Urhebers (wie bei Streamern).

## Quellen (Drittquellen)
- https://www.redditapis.com/blogs/how-to-get-reddit-api-key-2026
- https://www.redditapis.com/blogs/reddit-data-api-2026
- https://www.socialfetch.dev/guides/how-to-get-a-reddit-api-key
- https://www.wappkit.com/blog/reddit-api-credentials-guide-2025
- https://fetchlayer.dev/blog/reddit-api-closed-2026
- https://data365.co/blog/reddit-oauth-api-documentation
