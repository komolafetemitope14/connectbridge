CREATE TABLE orders (
    order_id varchar(64) PRIMARY KEY,
    client_scope varchar(255) NOT NULL,
    customer_id varchar(64) NOT NULL,
    status varchar(30) NOT NULL CHECK (status IN ('PENDING_BILLING', 'COMPLETED', 'FAILED')),
    total_amount numeric(19,2) NOT NULL CHECK (total_amount >= 0 AND total_amount <> 'NaN'::numeric),
    currency char(3) NOT NULL CHECK (currency = 'USD'),
    invoice_id varchar(64) UNIQUE,
    correlation_id varchar(128) NOT NULL,
    failure_code varchar(64),
    version bigint NOT NULL CHECK (version >= 0),
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    CHECK ((status = 'COMPLETED') = (invoice_id IS NOT NULL)),
    CHECK ((status = 'FAILED') = (failure_code IS NOT NULL))
);

CREATE TABLE order_items (
    order_item_id uuid PRIMARY KEY,
    order_id varchar(64) NOT NULL REFERENCES orders (order_id),
    product_id varchar(64) NOT NULL,
    quantity integer NOT NULL CHECK (quantity BETWEEN 1 AND 10000),
    unit_price numeric(19,2) NOT NULL CHECK (unit_price >= 0 AND unit_price <> 'NaN'::numeric),
    UNIQUE (order_id, product_id)
);

CREATE TABLE idempotency_records (
    client_scope varchar(255) NOT NULL,
    idempotency_key varchar(128) NOT NULL,
    request_fingerprint char(64) NOT NULL CHECK (request_fingerprint ~ '^[0-9a-f]{64}$'),
    order_id varchar(64) NOT NULL UNIQUE REFERENCES orders (order_id),
    acceptance_response jsonb NOT NULL CHECK (jsonb_typeof(acceptance_response) = 'object'),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (client_scope, idempotency_key)
);

CREATE TABLE audit_events (
    audit_id uuid PRIMARY KEY,
    order_id varchar(64) REFERENCES orders (order_id),
    actor varchar(255) NOT NULL,
    action varchar(64) NOT NULL,
    outcome varchar(30) NOT NULL,
    correlation_id varchar(128) NOT NULL,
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

CREATE INDEX middleware_outbox_schedule_idx ON outbox_events (publication_status, next_attempt_at);

CREATE INDEX order_client_created_idx ON orders (client_scope, created_at);
CREATE INDEX order_status_updated_idx ON orders (status, updated_at);
CREATE INDEX audit_correlation_idx ON audit_events (correlation_id);
CREATE INDEX audit_order_created_idx ON audit_events (order_id, created_at);

GRANT SELECT, INSERT ON orders, order_items, idempotency_records, audit_events, processed_messages,
    outbox_events TO cb_middleware_app;
GRANT UPDATE (status, invoice_id, failure_code, version, updated_at) ON orders TO cb_middleware_app;
