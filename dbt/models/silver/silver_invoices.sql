{{ config(materialized='external', location=silver_path('invoices')) }}

with source as (
    select *
    from read_parquet('{{ bronze_glob('invoices') }}', union_by_name=true, hive_partitioning=false)
),
deduped as (
    {{ dedup_by_key('select * from source', 'id') }}
)
select
    cast(id as integer) as id,
    cast(organization_id as integer) as organization_id,
    cast(subscription_id as integer) as subscription_id,
    cast(number as varchar) as number,
    cast(amount as decimal(12, 2)) as amount,
    cast(currency as varchar) as currency,
    cast(status as varchar) as status,
    {{ utc_normalize('issued_at') }} as issued_at,
    {{ utc_normalize('due_at') }} as due_at,
    {{ utc_normalize('paid_at') }} as paid_at
from deduped
