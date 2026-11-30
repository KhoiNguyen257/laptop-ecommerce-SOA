CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TYPE payment_status_enum AS ENUM (
    'INITIATED',
    'SUCCESS',
    'FAILED'
);

CREATE TABLE transactions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    order_id UUID NOT NULL,
    user_id UUID NOT NULL,
    amount NUMERIC(15, 2) NOT NULL CHECK (amount > 0),
    provider VARCHAR(30) NOT NULL DEFAULT 'VNPAY',
    vnp_txn_ref VARCHAR(100) UNIQUE NOT NULL,
    vnp_transaction_no VARCHAR(100) NULL,
    status payment_status_enum NOT NULL DEFAULT 'INITIATED',
    raw_callback_payload JSONB NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_transactions_order_id ON transactions(order_id);
CREATE INDEX idx_transactions_user_id ON transactions(user_id);
CREATE UNIQUE INDEX uq_transactions_order_success
    ON transactions(order_id)
    WHERE status = 'SUCCESS';