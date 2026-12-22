ALTER TABLE operators ADD COLUMN hash_n integer NOT NULL DEFAULT 32768
    CHECK (hash_n IN (32768,131072));
ALTER TABLE operators ALTER COLUMN hash_n SET DEFAULT 131072;
CREATE INDEX tickets_submission_rate ON tickets(submitted_by,created_at);
