-- Run as the administrator of the dedicated Phase 6 PostgreSQL instance.
\set ON_ERROR_STOP on
DO $$
DECLARE
    service text;
    other_service text;
BEGIN
    FOREACH service IN ARRAY ARRAY['crm','inventory','billing','middleware'] LOOP
        IF NOT has_database_privilege('cb_' || service || '_app', 'cb_' || service, 'CONNECT')
            OR has_database_privilege('cb_' || service || '_app', 'postgres', 'CONNECT')
            OR has_database_privilege('cb_' || service || '_app', 'cb_' || service, 'TEMP') THEN
            RAISE EXCEPTION 'Incorrect runtime database grants for %', service;
        END IF;
        FOREACH other_service IN ARRAY ARRAY['crm','inventory','billing','middleware'] LOOP
            IF other_service <> service AND (
                has_database_privilege('cb_' || service || '_app', 'cb_' || other_service, 'CONNECT')
                OR has_database_privilege('cb_' || service || '_migration', 'cb_' || other_service, 'CONNECT')
            ) THEN
                RAISE EXCEPTION 'Unexpected cross-service database access for %', service;
            END IF;
        END LOOP;
    END LOOP;
END $$;

\connect cb_crm
DO $$
BEGIN
    IF NOT has_table_privilege('cb_crm_app', 'customers', 'SELECT')
        OR has_table_privilege('cb_crm_app', 'customers', 'UPDATE')
        OR has_table_privilege('cb_crm_app', 'flyway_schema_history', 'SELECT')
        OR (SELECT count(*) FROM flyway_schema_history WHERE success AND version IS NOT NULL) <> 2
    THEN RAISE EXCEPTION 'CRM migration or grants check failed';
    END IF;
    BEGIN
        INSERT INTO customers VALUES ('CHECK', 'Invalid', 'UNKNOWN', now(), now());
        RAISE EXCEPTION 'Customer status constraint did not reject invalid data';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
END $$;

\connect cb_inventory
DO $$
BEGIN
    IF has_table_privilege('cb_inventory_app', 'products', 'UPDATE')
        OR (SELECT count(*) FROM flyway_schema_history WHERE success AND version IS NOT NULL) <> 2
    THEN RAISE EXCEPTION 'Inventory migration or grants check failed';
    END IF;
    BEGIN
        INSERT INTO products VALUES ('CHECK', 'Invalid', 0, 100000000000000000.00, 'USD', now(), now());
        RAISE EXCEPTION 'Product price precision constraint did not reject overflow';
    EXCEPTION WHEN numeric_value_out_of_range THEN NULL;
    END;
END $$;

\connect cb_billing
DO $$
BEGIN
    IF (SELECT count(*) FROM flyway_schema_history WHERE success AND version IS NOT NULL) <> 1
        OR has_table_privilege('cb_billing_app', 'invoices', 'DELETE')
        OR has_table_privilege('cb_billing_app', 'outbox_events', 'UPDATE')
    THEN RAISE EXCEPTION 'Billing migration or grants check failed';
    END IF;
END $$;

\connect cb_middleware
DO $$
BEGIN
    IF (SELECT count(*) FROM flyway_schema_history WHERE success AND version IS NOT NULL) <> 1
        OR has_column_privilege('cb_middleware_app', 'orders', 'total_amount', 'UPDATE')
        OR NOT has_column_privilege('cb_middleware_app', 'orders', 'status', 'UPDATE')
        OR has_table_privilege('cb_middleware_app', 'order_items', 'UPDATE')
    THEN RAISE EXCEPTION 'Middleware migration or grants check failed';
    END IF;
    BEGIN
        INSERT INTO order_items VALUES (gen_random_uuid(), 'no-such-order', 'PRD', 1, 1.20);
        RAISE EXCEPTION 'Order items foreign key did not reject an orphan';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO order_items VALUES (gen_random_uuid(), 'no-such-order', 'PRD', 10001, 1.20);
        RAISE EXCEPTION 'Order item quantity constraint did not reject overflow';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
END $$;

EXPLAIN (COSTS OFF) SELECT acceptance_response FROM idempotency_records
    WHERE client_scope = 'local-development' AND idempotency_key = 'example-key';
EXPLAIN (COSTS OFF) SELECT * FROM outbox_events
    WHERE publication_status = 'PENDING' AND next_attempt_at <= now()
    ORDER BY next_attempt_at LIMIT 20;
