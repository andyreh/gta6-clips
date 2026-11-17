-- Konten: Paid-Partnership-Label nur bei Instagram-Verbindung über Facebook Login möglich
ALTER TABLE accounts ADD COLUMN paid_label_ok INTEGER DEFAULT 0;
