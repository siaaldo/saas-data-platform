{{ config(materialized='external', location=gold_path('dim_date')) }}
-- depends_on: {{ ref('silver_subscriptions') }}
-- depends_on: {{ ref('silver_invoices') }}
-- depends_on: {{ ref('silver_usage_events') }}
-- depends_on: {{ ref('silver_support_tickets') }}

with bounds as (
    select
        cast(min(d) as date) as min_date,
        cast(max(d) as date) as max_date
    from (
        select started_at as d from read_parquet('{{ silver_path('subscriptions') }}')
        union all
        select issued_at as d from read_parquet('{{ silver_path('invoices') }}')
        union all
        select occurred_at as d from read_parquet('{{ silver_path('usage_events') }}')
        union all
        select created_at as d from read_parquet('{{ silver_path('support_tickets') }}')
    ) as all_dates
),
spine as (
    select cast(
        timestamp '2000-01-01' + (cast(i as integer) * interval 1 day) as date
    ) as date
    from range(0, 36500) as t(i)
),
dates as (
    select s.date
    from spine s, bounds b
    where s.date between b.min_date and b.max_date
)
select
    date,
    cast(extract(year from date) as integer) as year,
    cast(extract(quarter from date) as integer) as quarter,
    cast(extract(month from date) as integer) as month,
    cast(extract(day from date) as integer) as day,
    cast(dayofweek(date) as integer) as day_of_week,
    (dayofweek(date) in (0, 6)) as is_weekend
from dates
