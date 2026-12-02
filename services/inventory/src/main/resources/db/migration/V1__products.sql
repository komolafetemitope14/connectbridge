CREATE TABLE products (
    product_id varchar(64) PRIMARY KEY CHECK (product_id ~ '^[A-Za-z0-9._-]+$'),
    name varchar(255) NOT NULL,
    available_quantity integer NOT NULL CHECK (available_quantity >= 0),
    unit_price numeric(19,2) NOT NULL CHECK (unit_price >= 0 AND unit_price <> 'NaN'::numeric),
    currency char(3) NOT NULL CHECK (currency = 'USD'),
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL
);

GRANT SELECT ON products TO cb_inventory_app;
