{% macro lake_path(layer, name) -%}
{%- if target.name == 'test' -%}
{{ var('test_lake_root', '../data/test') }}/{{ layer }}/{{ name }}/{{ name }}.parquet
{%- else -%}
s3://{{ env_var('MINIO_BUCKET', 'lake') }}/{{ layer }}/{{ name }}/{{ name }}.parquet
{%- endif -%}
{%- endmacro %}

{% macro bronze_glob(table) -%}
{%- if target.name == 'test' -%}
{{ var('test_lake_root', '../data/test') }}/bronze/{{ table }}/*/data.parquet
{%- else -%}
s3://{{ env_var('MINIO_BUCKET', 'lake') }}/bronze/{{ table }}/*/data.parquet
{%- endif -%}
{%- endmacro %}

{% macro silver_path(table) -%}
{%- if target.name == 'test' -%}
{{ var('test_lake_root', '../data/test') }}/silver/{{ table }}/silver_{{ table }}.parquet
{%- else -%}
s3://{{ env_var('MINIO_BUCKET', 'lake') }}/silver/{{ table }}/silver_{{ table }}.parquet
{%- endif -%}
{%- endmacro %}

{% macro gold_path(mart) -%}
{{ lake_path('gold', mart) }}
{%- endmacro %}
