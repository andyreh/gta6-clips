-- Nachgeholte Twitch-VODs (Streams vor dem Kampagnenbeitritt oder Lücken im Puffer)
CREATE TABLE vod_backfill (
  video_id TEXT PRIMARY KEY, stream_id INTEGER REFERENCES streams(id), streamer_id INTEGER,
  created_at TEXT, duration_s INTEGER, candidates INTEGER DEFAULT 0, processed_at TEXT);
