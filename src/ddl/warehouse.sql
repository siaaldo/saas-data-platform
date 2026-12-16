-- Warehouse serving schema for the gold star-schema marts.
-- Column names and types match dbt/models/gold/*.

CREATE TABLE IF NOT EXISTS dim_date (
    date DATE PRIMARY KEY,
    year INTEGER NOT NULL,
    quarter INTEGER NOT NULL,
    month INTEGER NOT NULL,
    day INTEGER NOT NULL,
    day_of_week INTEGER NOT NULL,
    is_weekend BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_organization (
    organization_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    country TEXT NOT NULL,
    plan_tier TEXT NOT NULL,
    seats INTEGER NOT NULL,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_user (
    user_id INTEGER PRIMARY KEY,
    organization_id INTEGER NOT NULL,
    email TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL,
    last_active_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS fact_mrr_daily (
    organization_id INTEGER NOT NULL,
    date DATE NOT NULL,
    mrr NUMERIC(12, 2) NOT NULL,
    plan_tier TEXT NOT NULL,
    seats INTEGER NOT NULL,
    is_new BOOLEAN NOT NULL,
    is_churned BOOLEAN NOT NULL,
    PRIMARY KEY (organization_id, date)
);

CREATE TABLE IF NOT EXISTS fact_usage_daily (
    organization_id INTEGER NOT NULL,
    feature TEXT NOT NULL,
    date DATE NOT NULL,
    event_count BIGINT NOT NULL,
    distinct_users BIGINT NOT NULL,
    PRIMARY KEY (organization_id, feature, date)
);

CREATE TABLE IF NOT EXISTS fact_invoices (
    invoice_id INTEGER PRIMARY KEY,
    organization_id INTEGER NOT NULL,
    subscription_id INTEGER NOT NULL,
    number TEXT NOT NULL,
    amount NUMERIC(12, 2) NOT NULL,
    currency TEXT NOT NULL,
    status TEXT NOT NULL,
    issued_at TIMESTAMP NOT NULL,
    due_at TIMESTAMP NOT NULL,
    paid_at TIMESTAMP,
    issued_date DATE NOT NULL,
    is_paid BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_support (
    ticket_id INTEGER PRIMARY KEY,
    organization_id INTEGER NOT NULL,
    user_id INTEGER,
    subject TEXT NOT NULL,
    priority TEXT NOT NULL,
    status TEXT NOT NULL,
    channel TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL,
    first_response_at TIMESTAMP,
    resolved_at TIMESTAMP,
    first_response_minutes BIGINT,
    resolution_minutes BIGINT,
    satisfaction_score SMALLINT CHECK (
        satisfaction_score IS NULL OR (satisfaction_score BETWEEN 1 AND 5)
    )
);
