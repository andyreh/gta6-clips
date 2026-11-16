-- Signale (M5): ein Wert pro Sekunde und Stream, Zuschauer-Clips, verarbeitete Segmente.
CREATE TABLE signal_seconds (
  stream_id INTEGER NOT NULL, t INTEGER NOT NULL,      -- t = Unix-Sekunde (Wanduhr, Sendezeit)
  chat REAL, chat_hype REAL, audio REAL,
  PRIMARY KEY (stream_id, t)) WITHOUT ROWID;

CREATE TABLE viewer_clips (
  clip_id TEXT PRIMARY KEY, stream_id INTEGER NOT NULL, moment_t REAL NOT NULL,
  views INTEGER, created_at TEXT, last_checked_at TEXT);
CREATE INDEX viewer_clips_stream ON viewer_clips(stream_id, moment_t);

CREATE TABLE processed_segments (path TEXT PRIMARY KEY, stream_id INTEGER, processed_at TEXT);

ALTER TABLE candidates ADD COLUMN peak_t REAL;
ALTER TABLE candidates ADD COLUMN created_at TEXT;
CREATE INDEX candidates_stream ON candidates(stream_id, peak_t);
