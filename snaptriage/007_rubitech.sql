ALTER TABLE tickets
    ADD COLUMN device_serial text,
    ADD COLUMN province_ambassador text;

CREATE INDEX IF NOT EXISTS tickets_device_serial ON tickets(environment, device_serial);
