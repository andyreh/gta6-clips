-- Pflicht-Wasserzeichen einer Kampagne (z. B. JShock: Twitch-Name), wird ins Video gelegt
ALTER TABLE campaigns ADD COLUMN watermark_path TEXT;
