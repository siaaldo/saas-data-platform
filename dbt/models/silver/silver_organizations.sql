{{ config(materialized='external', location=silver_path('organizations')) }}

with source as (
    select *
    from read_parquet('{{ bronze_glob('organizations') }}', union_by_name=true, hive_partitioning=false)
),
deduped as (
    {{ dedup_by_key('select * from source', 'id') }}
)
select
    cast(id as integer) as id,
    cast(name as varchar) as name,
    cast(country as varchar) as country,
    cast(plan_tier as varchar) as plan_tier,
    cast(seats as integer) as seats,
    {{ utc_normalize('created_at') }} as created_at,
    {{ utc_normalize('updated_at') }} as updated_at
from deduped
