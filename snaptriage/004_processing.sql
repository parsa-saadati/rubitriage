ALTER TABLE tickets
    ADD COLUMN image_data bytea,
    ADD COLUMN image_mime text,
    ADD COLUMN observations jsonb NOT NULL DEFAULT '{}',
    DROP CONSTRAINT tickets_status_check,
    DROP CONSTRAINT tickets_check,
    ADD CHECK (status IN ('Queued','Analyzing Log','Analyzing Image','Generating Triage','Ready','Needs Human Review')),
    ADD CHECK ((status IN ('Ready','Needs Human Review')) = (outcome IS NOT NULL));
ALTER TABLE jobs
    ADD COLUMN stage text NOT NULL DEFAULT 'log' CHECK (stage IN ('log','image','merge')),
    ADD COLUMN attempts integer NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 3),
    ADD COLUMN owner uuid,
    ADD COLUMN lease_until timestamptz,
    ADD COLUMN next_run timestamptz NOT NULL DEFAULT now();
CREATE TABLE ticket_events (
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket_id uuid NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    stage text NOT NULL,
    attempt integer NOT NULL,
    event text NOT NULL,
    at timestamptz NOT NULL DEFAULT clock_timestamp(),
    reason text,
    next_run timestamptz
);
CREATE INDEX ticket_events_ticket ON ticket_events(ticket_id,seq);
