-- Datenmodell laut Handoff Abschnitt 5, ergänzt um flags, costs, streamers.notes.

CREATE TABLE streamers (
  id INTEGER PRIMARY KEY, display_name TEXT NOT NULL,
  platform TEXT NOT NULL CHECK (platform IN ('twitch','kick','youtube')),
  platform_user_id TEXT, login TEXT NOT NULL, language TEXT,
  layout_json TEXT,
  credit_handle TEXT,
  status TEXT NOT NULL DEFAULT 'unknown' CHECK (status IN ('allowed','watch','blocked','unknown')),
  notes TEXT,
  UNIQUE(platform, login));

CREATE TABLE campaigns (
  id INTEGER PRIMARY KEY, external_id TEXT, source TEXT,
  title TEXT, url TEXT, pay_model TEXT CHECK (pay_model IN ('cpm','pool','flat','none')),
  rate_per_1k_usd REAL, pool_usd REAL, min_payout_usd REAL, max_payout_usd REAL,
  min_views_threshold INTEGER, submit_deadline_minutes INTEGER,
  audience_geo_rule TEXT, language_rule TEXT, ai_content_forbidden INTEGER DEFAULT 0,
  budget_left_usd REAL, starts_at TEXT, ends_at TEXT,
  status TEXT CHECK (status IN ('seen','joined','active','exhausted','ended','rejected')),
  raw_json TEXT, last_checked_at TEXT,
  UNIQUE(source, external_id));

CREATE TABLE permissions (
  id INTEGER PRIMARY KEY, streamer_id INTEGER NOT NULL REFERENCES streamers(id),
  kind TEXT NOT NULL CHECK (kind IN ('campaign','direct_written','direct_oauth','public_statement')),
  campaign_id INTEGER REFERENCES campaigns(id),
  evidence_path TEXT, evidence_url TEXT,
  footage_from TEXT, footage_until TEXT,
  valid_from TEXT NOT NULL, valid_until TEXT,
  target_platforms TEXT NOT NULL,
  languages TEXT NOT NULL,
  ingest_modes TEXT NOT NULL,
  credit_required INTEGER DEFAULT 1, credit_text TEXT,
  required_hashtags TEXT, required_description TEXT,
  disclosure_required INTEGER DEFAULT 0,
  forbidden TEXT,
  translation_allowed INTEGER DEFAULT 0, compilation_allowed INTEGER DEFAULT 0,
  oauth_token_ref TEXT,
  confirmed_by_owner_at TEXT,
  revoked_at TEXT, notes TEXT,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
  CHECK (evidence_path IS NOT NULL OR evidence_url IS NOT NULL),
  CHECK (kind <> 'campaign' OR campaign_id IS NOT NULL));

CREATE TABLE blocklist (id INTEGER PRIMARY KEY, kind TEXT, value TEXT, reason TEXT, created_at TEXT,
  UNIQUE(kind, value));

CREATE TABLE accounts (
  id INTEGER PRIMARY KEY, platform TEXT, handle TEXT, language TEXT, brand TEXT,
  zernio_account_id TEXT, daily_cap INTEGER, min_gap_minutes INTEGER,
  status TEXT DEFAULT 'active', warmup_started_at TEXT);

CREATE TABLE streams (
  id INTEGER PRIMARY KEY, streamer_id INTEGER, platform_stream_id TEXT, title TEXT,
  game TEXT, started_at TEXT, ended_at TEXT, peak_viewers INTEGER, buffer_dir TEXT);

CREATE TABLE candidates (
  id INTEGER PRIMARY KEY, stream_id INTEGER, t_start REAL, t_end REAL, wall_start TEXT,
  signals_json TEXT, fused_score REAL, transcript_json TEXT,
  prefilter_json TEXT, chief_json TEXT, status TEXT, reject_reason TEXT);

CREATE TABLE clips (
  id INTEGER PRIMARY KEY, candidate_id INTEGER, permission_id INTEGER, variant TEXT,
  language TEXT, file_path TEXT, duration REAL, layout TEXT, caption_style TEXT,
  hook_text TEXT, gate_json TEXT, gate_passed INTEGER, approved_by TEXT, created_at TEXT);

CREATE TABLE posts (
  id INTEGER PRIMARY KEY, clip_id INTEGER, account_id INTEGER, title TEXT, description TEXT,
  hashtags TEXT, is_paid INTEGER, scheduled_at TEXT, posted_at TEXT, platform_post_id TEXT,
  url TEXT, status TEXT, error TEXT, idempotency_key TEXT UNIQUE);

CREATE TABLE submissions (
  id INTEGER PRIMARY KEY, post_id INTEGER, campaign_id INTEGER, method TEXT,
  due_at TEXT, submitted_at TEXT, status TEXT, approved_views INTEGER, payout_usd REAL);

CREATE TABLE metrics (post_id INTEGER, pulled_at TEXT, views INTEGER, likes INTEGER,
  comments INTEGER, shares INTEGER, avg_watch_s REAL);

CREATE TABLE jobs (id INTEGER PRIMARY KEY, kind TEXT, payload TEXT, run_at TEXT,
  attempts INTEGER DEFAULT 0, status TEXT, last_error TEXT);
CREATE INDEX jobs_due ON jobs(status, run_at);

CREATE TABLE audit_log (id INTEGER PRIMARY KEY, at TEXT, actor TEXT, action TEXT,
  subject TEXT, decision TEXT, reason TEXT, details_json TEXT);

-- Persistente Schalter (z. B. Notbremse), überleben Neustarts.
CREATE TABLE flags (name TEXT PRIMARY KEY, value TEXT NOT NULL, set_at TEXT NOT NULL, set_by TEXT);

-- Kosten je Modellaufruf (R9).
CREATE TABLE costs (id INTEGER PRIMARY KEY, at TEXT NOT NULL, model TEXT NOT NULL, purpose TEXT,
  input_tokens INTEGER DEFAULT 0, output_tokens INTEGER DEFAULT 0,
  cache_read_tokens INTEGER DEFAULT 0, cache_write_tokens INTEGER DEFAULT 0,
  audio_seconds REAL DEFAULT 0, usd REAL NOT NULL, eur REAL NOT NULL);
CREATE INDEX costs_at ON costs(at);
