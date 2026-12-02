CREATE TABLE customers (
    customer_id varchar(64) PRIMARY KEY CHECK (customer_id ~ '^[A-Za-z0-9._-]+$'),
    name varchar(255) NOT NULL,
    status varchar(20) NOT NULL CHECK (status IN ('ACTIVE', 'INACTIVE')),
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL
);

GRANT SELECT ON customers TO cb_crm_app;
