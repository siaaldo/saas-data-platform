{{ config(materialized='external', location=gold_path('dim_organization')) }}
-- depends_on: {{ ref('silver_organizations') }}

select
    cast(id as integer) as organization_id,
    cast(name as varchar) as name,
    cast(country as varchar) as country,
    cast(plan_tier as varchar) as plan_tier,
    cast(seats as integer) as seats,
    created_at,
    updated_at
from read_parquet('{{ silver_path('organizations') }}')
