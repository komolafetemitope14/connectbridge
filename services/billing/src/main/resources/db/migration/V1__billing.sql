CREATE TABLE invoices (
    invoice_id varchar(64) PRIMARY KEY,
    order_id varchar(64) NOT NULL UNIQUE,
    customer_id varchar(64) NOT NULL,
    total_amount numeric(19,2) NOT NULL CHECK (total_amount >= 0 AND total_amount <> 'NaN'::numeric),
    currency char(3) NOT NULL CHECK (currency = 'USD'),
    status varchar(20) NOT NULL CHECK (status = 'ISSUED'),
    created_at timestamptz NOT NULL
);

CREATE TABLE processed_messages (
    consumer_name varchar(100) NOT NULL,
    event_id uuid NOT NULL,
    processed_at timestamptz NOT NULL,
    PRIMARY KEY (consumer_name, event_id)
);

CREATE TABLE outbox_events (
    event_id uuid PRIMARY KEY,
    aggregate_type varchar(64) NOT NULL,
    aggregate_id varchar(64) NOT NULL,
    event_type varchar(100) NOT NULL,
    schema_version integer NOT NULL CHECK (schema_version > 0),
    correlation_id varchar(128) NOT NULL,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    publication_status varchar(20) NOT NULL CHECK (publication_status IN ('PENDING', 'PUBLISHED')),
    attempt_count integer NOT NULL CHECK (attempt_count >= 0),
    next_attempt_at timestamptz,
    created_at timestamptz NOT NULL,
    published_at timestamptz,
    CHECK ((publication_status = 'PUBLISHED') = (published_at IS NOT NULL))
);

CREATE INDEX billing_outbox_schedule_idx ON outbox_events (publication_status, next_attempt_at);

GRANT SELECT, INSERT ON invoices, processed_messages, outbox_events TO cb_billing_app;
