-- Öffentliche Clip-Erlaubnis (Regel-Vorschlag Punkt 1): welche Kanäle wann geprüft wurden
CREATE TABLE policy_checks (
  platform TEXT NOT NULL, login TEXT NOT NULL, checked_at TEXT NOT NULL, permission_id INTEGER,
  PRIMARY KEY (platform, login));
