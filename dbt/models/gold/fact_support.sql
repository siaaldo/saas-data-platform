{{ config(materialized='external', location=gold_path('fact_support')) }}
-- depends_on: {{ ref('silver_support_tickets') }}

select
    cast(id as integer) as ticket_id,
    cast(organization_id as integer) as organization_id,
    cast(user_id as integer) as user_id,
    cast(subject as varchar) as subject,
    cast(priority as varchar) as priority,
    cast(status as varchar) as status,
    cast(channel as varchar) as channel,
    created_at,
    first_response_at,
    resolved_at,
    cast(date_diff('minute', created_at, first_response_at) as bigint) as first_response_minutes,
    cast(date_diff('minute', created_at, resolved_at) as bigint) as resolution_minutes,
    cast(satisfaction_score as smallint) as satisfaction_score
from read_parquet('{{ silver_path('support_tickets') }}')
