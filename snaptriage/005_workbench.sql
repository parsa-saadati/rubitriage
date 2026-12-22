ALTER TABLE jobs DROP CONSTRAINT jobs_stage_check, ADD CHECK (stage IN ('log','image','search','merge'));
ALTER TABLE tickets DROP CONSTRAINT tickets_status_check, ADD CHECK (status IN
('Queued','Analyzing Log','Analyzing Image','Searching Docs','Generating Triage','Ready','Needs Human Review'));
UPDATE jobs SET stage='search' WHERE stage='merge' AND owner IS NULL;
CREATE TABLE document_chunks (
 chunk_id text PRIMARY KEY, doc_id text NOT NULL REFERENCES product_documents(id) ON DELETE CASCADE,
 version int NOT NULL, title text NOT NULL, url text NOT NULL, body text NOT NULL,
 codes text[] NOT NULL, embedding real[] NOT NULL, fingerprint text NOT NULL
);
CREATE TABLE index_runs (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, at timestamptz DEFAULT now(),
 model text NOT NULL, chunks int NOT NULL, tokens int NOT NULL, cost_usd numeric NOT NULL DEFAULT 0);
CREATE TABLE model_calls (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, ticket_id uuid NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
 stage text NOT NULL, attempt int NOT NULL, model text NOT NULL, tariff text NOT NULL,
 started_at timestamptz NOT NULL DEFAULT clock_timestamp(), ended_at timestamptz,
 input_tokens int, cached_tokens int, output_tokens int, cost_usd numeric, error_code text
);
CREATE INDEX calls_ticket ON model_calls(ticket_id);
CREATE TABLE issue_exports (
 ticket_id uuid NOT NULL REFERENCES tickets(id) ON DELETE CASCADE, repo text NOT NULL, state text NOT NULL,
 number int, url text, labels text[] NOT NULL DEFAULT '{}', problem text,
 updated_at timestamptz NOT NULL DEFAULT clock_timestamp(), approved_by text NOT NULL,
 PRIMARY KEY (ticket_id,repo)
);
ALTER TABLE tickets ADD COLUMN raw_purged_at timestamptz;
