{{ config(materialized='external', location=gold_path('dim_user')) }}
-- depends_on: {{ ref('silver_users') }}

select
    cast(id as integer) as user_id,
    cast(organization_id as integer) as organization_id,
    cast(email as varchar) as email,
    cast(full_name as varchar) as full_name,
    cast(role as varchar) as role,
    cast(status as varchar) as status,
    created_at,
    last_active_at
from read_parquet('{{ silver_path('users') }}')
