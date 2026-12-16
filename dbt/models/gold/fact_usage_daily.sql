{% set export_hook -%}
COPY (SELECT * FROM {{ this }}) TO '{{ gold_path('fact_usage_daily') }}' (FORMAT PARQUET, OVERWRITE_OR_IGNORE)
{%- endset %}
{{
    config(
        materialized='incremental',
        unique_key=['organization_id', 'feature', 'date'],
        incremental_strategy='delete+insert',
        post_hook=export_hook
    )
}}
-- depends_on: {{ ref('silver_usage_events') }}

with events as (
    select
        organization_id,
        user_id,
        feature,
        occurred_at
    from read_parquet('{{ silver_path('usage_events') }}')
    {% if is_incremental() %}
    where cast(occurred_at as date) >= (
        select coalesce(max(date), date '1900-01-01') from {{ this }}
    )
    {% endif %}
)
select
    cast(organization_id as integer) as organization_id,
    cast(feature as varchar) as feature,
    cast(occurred_at as date) as date,
    cast(count(*) as bigint) as event_count,
    cast(count(distinct user_id) as bigint) as distinct_users
from events
group by 1, 2, 3
