CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TYPE shipment_status_enum AS ENUM (
    'READY_TO_PICK',
    'DELIVERING',
    'DELIVERED',
    'RETURNED'
);

CREATE TABLE shipments (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    order_id UUID UNIQUE NOT NULL,
    provider VARCHAR(30) NOT NULL DEFAULT 'GHN',
    tracking_code VARCHAR(50) UNIQUE NOT NULL,
    shipping_fee NUMERIC(15, 2) NOT NULL CHECK (shipping_fee >= 0),
    weight_gram INT NOT NULL CHECK (weight_gram > 0),
    receiver_info JSONB NOT NULL,
    status shipment_status_enum NOT NULL DEFAULT 'READY_TO_PICK',
    raw_webhook_logs JSONB NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_shipments_order_id ON shipments(order_id);
CREATE INDEX idx_shipments_tracking_code ON shipments(tracking_code);