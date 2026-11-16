-- Publisher (M9)
ALTER TABLE posts ADD COLUMN zernio_post_id TEXT;
ALTER TABLE posts ADD COLUMN platform TEXT;
ALTER TABLE posts ADD COLUMN live INTEGER DEFAULT 0;
ALTER TABLE accounts ADD COLUMN profile_name TEXT;
ALTER TABLE clips ADD COLUMN media_url TEXT;
ALTER TABLE clips ADD COLUMN media_url_at TEXT;
CREATE UNIQUE INDEX accounts_zernio ON accounts(zernio_account_id);
