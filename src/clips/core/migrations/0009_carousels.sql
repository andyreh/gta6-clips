-- Bild-Karussells (Kanalvorstellung u. a.): Freigabe per Telegram, Posten erst nach Andys Live-Freigabe
CREATE TABLE carousels (
    id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL,
    lang TEXT NOT NULL,
    dir TEXT NOT NULL,
    caption TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'review',   -- review | approved | rejected | posted
    created_at TEXT NOT NULL,
    decided_at TEXT,
    posted_at TEXT
);
