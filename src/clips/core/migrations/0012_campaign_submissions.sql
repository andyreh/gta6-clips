-- Einreichen bei der Kampagnen-Börse möglich? 0 = trotzdem posten, aber keine Einreichungs-Aufforderung (Andy, 18.11.: Tomo)
ALTER TABLE campaigns ADD COLUMN submissions_open INTEGER DEFAULT 1;
