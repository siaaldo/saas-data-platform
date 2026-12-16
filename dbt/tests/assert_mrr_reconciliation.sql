-- Custom dbt test: for every date, SUM(mrr) in fact_mrr_daily must equal
-- SUM(mrr) of subscriptions active as of that date (tolerance +/- 0.01).
-- depends_on: {{ ref('fact_mrr_daily') }}
-- depends_on: {{ ref('silver_subscriptions') }}

with
subs as (
    select started_at, ended_at, mrr
    from read_parquet('{{ silver_path('subscriptions') }}')
    where status in ('active', 'past_due', 'canceled')
),
bounds as (
    select
        cast(min(started_at) as date) as min_date,
        cast(max(coalesce(ended_at, started_at)) as date) as max_date
    from subs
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
),
expected as (
    select
        d.date,
        cast(coalesce(sum(s.mrr), 0) as decimal(18, 2)) as expected_mrr
    from dates as d
    left join subs as s
      on cast(s.started_at as date) <= d.date
     and (s.ended_at is null or d.date < cast(s.ended_at as date))
    group by d.date
),
actual as (
    select
        date,
        cast(sum(mrr) as decimal(18, 2)) as actual_mrr
    from read_parquet('{{ gold_path('fact_mrr_daily') }}')
    group by date
)
select
    e.date,
    e.expected_mrr,
    coalesce(a.actual_mrr, 0) as actual_mrr
from expected as e
left join actual as a
  on e.date = a.date
where abs(e.expected_mrr - coalesce(a.actual_mrr, 0)) > 0.01
