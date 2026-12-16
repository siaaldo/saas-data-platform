{{ config(materialized='external', location=silver_path('users')) }}

with source as (
    select *
    from read_parquet('{{ bronze_glob('users') }}', union_by_name=true, hive_partitioning=false)
),
deduped as (
    {{ dedup_by_key('select * from source', 'id') }}
)
select
    cast(id as integer) as id,
    cast(organization_id as integer) as organization_id,
    cast(email as varchar) as email,
    cast(full_name as varchar) as full_name,
    cast(role as varchar) as role,
    cast(status as varchar) as status,
    {{ utc_normalize('created_at') }} as created_at,
    {{ utc_normalize('last_active_at') }} as last_active_at
from deduped
