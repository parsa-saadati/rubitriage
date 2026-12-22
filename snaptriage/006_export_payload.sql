ALTER TABLE issue_exports ADD COLUMN payload jsonb, ADD COLUMN owner uuid,
 ADD COLUMN created_at timestamptz NOT NULL DEFAULT clock_timestamp();
