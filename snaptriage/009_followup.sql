ALTER TABLE tickets ADD COLUMN followup_state text NOT NULL DEFAULT 'open'
    CHECK (followup_state IN ('open','referred','resolved'));
CREATE TABLE followup_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket_id uuid NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    state text NOT NULL CHECK (state IN ('open','referred','resolved')),
    note text NOT NULL, operator text NOT NULL, at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX followup_history ON followup_events(ticket_id, id);
