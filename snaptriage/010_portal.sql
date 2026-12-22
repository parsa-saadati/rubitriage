ALTER TABLE operators DROP CONSTRAINT operators_role_check;
ALTER TABLE operators ADD CHECK (role IN ('operator','lead','ambassador')),
    ADD COLUMN active boolean NOT NULL DEFAULT true;
ALTER TABLE tickets ADD COLUMN submitted_by text REFERENCES operators(username),
    ADD COLUMN reporter text REFERENCES operators(username),
    ADD COLUMN workflow text NOT NULL DEFAULT 'processing' CHECK (workflow IN ('processing','support','ambassador','closed')),
    ADD COLUMN revision integer NOT NULL DEFAULT 0;
UPDATE tickets SET workflow=CASE WHEN followup_state='resolved' THEN 'closed' ELSE 'support' END
WHERE status IN ('Ready','Needs Human Review');
CREATE INDEX tickets_owner ON tickets(environment,reporter,created_at DESC);
CREATE INDEX tickets_queue ON tickets(environment,workflow,updated_at DESC);
CREATE TABLE ticket_messages (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket_id uuid NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    sender text NOT NULL CHECK (sender IN ('system','operator','ambassador')),
    body text NOT NULL, at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ticket_messages_thread ON ticket_messages(ticket_id,id);
CREATE TABLE portal_activity (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    environment text NOT NULL, actor text NOT NULL, action text NOT NULL, target text NOT NULL,
    at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX portal_activity_env ON portal_activity(environment,id DESC);
CREATE TABLE login_attempts (bucket text NOT NULL, at timestamptz NOT NULL DEFAULT now());
CREATE INDEX login_attempts_window ON login_attempts(bucket,at);
ALTER TABLE model_calls ADD COLUMN reserved_usd numeric,
    ADD COLUMN remote boolean NOT NULL DEFAULT false;
UPDATE model_calls SET remote=true WHERE tariff <> 'local';
CREATE INDEX model_remote_window ON model_calls(started_at,ticket_id) WHERE remote;
-- Retire the previously issued anonymous demo sessions.
UPDATE operators SET active=false WHERE environment=username AND username ~ '^demo-[0-9a-f]{32}$';
