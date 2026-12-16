{{ config(materialized='external', location=silver_path('usage_events')) }}

with source as (
    select *
    from read_parquet('{{ bronze_glob('usage_events') }}', union_by_name=true, hive_partitioning=false)
),
deduped as (
    {{ dedup_by_key('select * from source', 'id') }}
)
select
    cast(id as bigint) as id,
    cast(organization_id as integer) as organization_id,
    cast(user_id as integer) as user_id,
    cast(feature as varchar) as feature,
    cast(event_type as varchar) as event_type,
    {{ utc_normalize('occurred_at') }} as occurred_at,
    cast(payload as varchar) as payload
from deduped
