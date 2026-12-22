ALTER TABLE tickets ADD COLUMN checked_safeguards text[] NOT NULL DEFAULT '{}';
CREATE TABLE image_requests (peer text NOT NULL, received_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE INDEX image_requests_window ON image_requests(received_at);
CREATE INDEX image_requests_peer ON image_requests(peer, received_at);
