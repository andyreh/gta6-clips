-- Kampagnen-Monitor (M2): Treffer und Meldungen nachhalten.
ALTER TABLE campaigns ADD COLUMN first_seen_at TEXT;
ALTER TABLE campaigns ADD COLUMN source_state TEXT;
ALTER TABLE campaigns ADD COLUMN match_reason TEXT;
ALTER TABLE campaigns ADD COLUMN notified_at TEXT;
ALTER TABLE campaigns ADD COLUMN brand TEXT;
ALTER TABLE campaigns ADD COLUMN platforms TEXT;
