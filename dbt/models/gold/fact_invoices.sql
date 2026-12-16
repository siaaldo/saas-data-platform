{{ config(materialized='external', location=gold_path('fact_invoices')) }}
-- depends_on: {{ ref('silver_invoices') }}

select
    cast(id as integer) as invoice_id,
    cast(organization_id as integer) as organization_id,
    cast(subscription_id as integer) as subscription_id,
    cast(number as varchar) as number,
    cast(amount as decimal(12, 2)) as amount,
    cast(currency as varchar) as currency,
    cast(status as varchar) as status,
    issued_at,
    due_at,
    paid_at,
    cast(issued_at as date) as issued_date,
    (paid_at is not null) as is_paid
from read_parquet('{{ silver_path('invoices') }}')
