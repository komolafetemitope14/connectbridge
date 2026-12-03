ALTER TABLE outbox_events
    ADD COLUMN lease_token uuid,
    ADD COLUMN lease_until timestamptz,
    ADD COLUMN last_error_code varchar(32),
    ADD CHECK ((lease_token IS NULL) = (lease_until IS NULL));

GRANT UPDATE (publication_status, attempt_count, next_attempt_at, published_at,
    lease_token, lease_until, last_error_code) ON outbox_events TO cb_middleware_app;
