CREATE TABLE IF NOT EXISTS tickets (
    id uuid PRIMARY KEY,
    environment text NOT NULL,
    request_key text,
    request_hash text NOT NULL,
    description text NOT NULL,
    log_text text NOT NULL,
    status text NOT NULL DEFAULT 'Queued'
        CHECK (status IN ('Queued','Ready','Needs Human Review')),
    outcome jsonb,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (environment, request_key),
    CHECK ((status = 'Queued') = (outcome IS NULL))
);
CREATE TABLE IF NOT EXISTS jobs (
    ticket_id uuid PRIMARY KEY REFERENCES tickets(id),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS jobs_fifo ON jobs(created_at, ticket_id);
