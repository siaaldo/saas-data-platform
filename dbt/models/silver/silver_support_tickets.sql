{{ config(materialized='external', location=silver_path('support_tickets')) }}

with source as (
    select *
    from read_parquet('{{ bronze_glob('support_tickets') }}', union_by_name=true, hive_partitioning=false)
),
deduped as (
    {{ dedup_by_key('select * from source', 'id') }}
)
select
    cast(id as integer) as id,
    cast(organization_id as integer) as organization_id,
    cast(user_id as integer) as user_id,
    cast(subject as varchar) as subject,
    cast(priority as varchar) as priority,
    cast(status as varchar) as status,
    cast(channel as varchar) as channel,
    {{ utc_normalize('created_at') }} as created_at,
    {{ utc_normalize('first_response_at') }} as first_response_at,
    {{ utc_normalize('resolved_at') }} as resolved_at,
    cast(satisfaction_score as smallint) as satisfaction_score
from deduped
