CREATE TABLE IF NOT EXISTS operators (
    username text PRIMARY KEY,
    environment text NOT NULL,
    role text NOT NULL CHECK (role IN ('operator','lead')),
    salt bytea NOT NULL,
    password_hash bytea NOT NULL
);

CREATE TABLE IF NOT EXISTS operator_sessions (
    token_hash bytea PRIMARY KEY,
    username text NOT NULL REFERENCES operators(username) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS session_expiry ON operator_sessions(expires_at);
CREATE INDEX IF NOT EXISTS tickets_environment_created ON tickets(environment, created_at DESC, id DESC);
