-- Automatische Antworten auf Kommentare unter eigenen Posts (Andy, 18.11.)
CREATE TABLE comment_replies (
  comment_id TEXT PRIMARY KEY, post_id TEXT NOT NULL, platform TEXT, account_id TEXT,
  comment TEXT, reply TEXT, status TEXT NOT NULL, created_at TEXT NOT NULL);
