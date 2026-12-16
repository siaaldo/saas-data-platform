{{ config(materialized='external', location=silver_path('subscriptions')) }}

with source as (
    select *
    from read_parquet('{{ bronze_glob('subscriptions') }}', union_by_name=true, hive_partitioning=false)
),
deduped as (
    {{ dedup_by_key('select * from source', 'id') }}
)
select
    cast(id as integer) as id,
    cast(organization_id as integer) as organization_id,
    cast(plan_tier as varchar) as plan_tier,
    cast(status as varchar) as status,
    cast(mrr as decimal(12, 2)) as mrr,
    cast(seats as integer) as seats,
    {{ utc_normalize('started_at') }} as started_at,
    {{ utc_normalize('ended_at') }} as ended_at,
    {{ utc_normalize('trial_end_at') }} as trial_end_at
from deduped
