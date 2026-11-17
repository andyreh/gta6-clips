-- Automatisch ausgelesene Kampagnenregeln
ALTER TABLE campaigns ADD COLUMN details_json TEXT;
ALTER TABLE campaigns ADD COLUMN rules_json TEXT;
ALTER TABLE campaigns ADD COLUMN extra_rules TEXT;
