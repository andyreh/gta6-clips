-- Discovery (M3): Live-Status, Priorität, Outreach-Kandidaten.
ALTER TABLE streams ADD COLUMN platform TEXT;
ALTER TABLE streams ADD COLUMN language TEXT;
ALTER TABLE streams ADD COLUMN viewer_count INTEGER;
ALTER TABLE streams ADD COLUMN priority REAL;
ALTER TABLE streams ADD COLUMN eligible_permission_id INTEGER;
ALTER TABLE streams ADD COLUMN ingest_mode TEXT;
ALTER TABLE streams ADD COLUMN last_seen_at TEXT;
CREATE UNIQUE INDEX streams_platform_id ON streams(platform, platform_stream_id);

CREATE TABLE outreach_candidates (
  id INTEGER PRIMARY KEY, platform TEXT NOT NULL, login TEXT NOT NULL, display_name TEXT,
  platform_user_id TEXT, language TEXT, max_viewers INTEGER, last_title TEXT,
  first_seen_at TEXT, last_seen_at TEXT, exported_at TEXT,
  UNIQUE(platform, login));
