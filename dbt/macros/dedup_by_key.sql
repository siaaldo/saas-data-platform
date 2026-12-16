{% macro dedup_by_key(relation_sql, key, order_col='_load_date') %}
select * exclude (_load_date, _rn)
from (
    select
        *,
        row_number() over (
            partition by {{ key }}
            order by {{ order_col }} desc
        ) as _rn
    from ({{ relation_sql }}) as _src
) as _deduped
where _rn = 1
{% endmacro %}
