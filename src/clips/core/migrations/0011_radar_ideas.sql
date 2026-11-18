-- Themenradar: Post-Ideen des Tages; Andy wählt per Knopf, welche als Karussell gebaut wird
CREATE TABLE radar_ideas (
  id INTEGER PRIMARY KEY, day TEXT NOT NULL, idea_json TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed','building','built','failed')),
  created_at TEXT NOT NULL);
