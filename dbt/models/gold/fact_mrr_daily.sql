{{ config(materialized='external', location=gold_path('fact_mrr_daily')) }}
-- depends_on: {{ ref('dim_date') }}
-- depends_on: {{ ref('silver_subscriptions') }}

with dates as (
    select date from read_parquet('{{ gold_path('dim_date') }}')
),
subs as (
    select
        organization_id,
        plan_tier,
        seats,
        mrr,
        started_at,
        ended_at
    from read_parquet('{{ silver_path('subscriptions') }}')
    where status in ('active', 'past_due', 'canceled')
),
joined as (
    select
        s.organization_id,
        d.date,
        s.mrr,
        s.plan_tier,
        s.seats,
        case when cast(s.started_at as date) = d.date then 1 else 0 end as is_new_flag,
        case
            when s.ended_at is not null
             and date_diff('day', d.date, cast(s.ended_at as date)) = 1 then 1
            else 0
        end as is_churned_flag
    from dates as d
    join subs as s
      on cast(s.started_at as date) <= d.date
     and (s.ended_at is null or d.date < cast(s.ended_at as date))
)
select
    cast(organization_id as integer) as organization_id,
    date,
    cast(sum(mrr) as decimal(12, 2)) as mrr,
    cast(max(plan_tier) as varchar) as plan_tier,
    cast(sum(seats) as integer) as seats,
    (max(is_new_flag) = 1) as is_new,
    (max(is_churned_flag) = 1) as is_churned
from joined
group by organization_id, date
