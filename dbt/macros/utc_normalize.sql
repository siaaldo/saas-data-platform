{% macro utc_normalize(column) -%}
cast(timezone('UTC', {{ column }}) as timestamp)
{%- endmacro %}
