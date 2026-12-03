CREATE UNIQUE INDEX billing_one_rejection_per_order_idx ON outbox_events (aggregate_id)
    WHERE event_type = 'BillingFailed';
