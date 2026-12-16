"""Publish gold Parquet marts from MinIO into the warehouse Postgres."""

from __future__ import annotations

import psycopg
from dagster import MaterializeResult, asset

from orchestrator.assets.dbt_build import dbt_build
from orchestrator.partitions import daily_partitions, safe_partition_key
from src.generator.seed_warehouse import apply_warehouse_ddl
from src.publish import gold_parquet_path, publish_marts
from src.settings import get_settings


@asset(
    partitions_def=daily_partitions,
    deps=[dbt_build],
    required_resource_keys={"duckdb"},
    group_name="publish",
)
def publish_gold(context) -> MaterializeResult:
    """Load each gold mart from ``s3://lake/gold/<mart>/*.parquet`` to warehouse-db."""
    settings = get_settings()

    # Keep the warehouse schema in sync with src/ddl/warehouse.sql.
    with psycopg.connect(settings.warehouse_dsn()) as pg_conn:
        apply_warehouse_ddl(pg_conn)
        pg_conn.commit()

    con = context.resources.duckdb
    con.execute(
        f"ATTACH '{settings.warehouse_conninfo()}' AS warehouse (TYPE POSTGRES, READ_WRITE)"
    )
    root = settings.bronze_root()  # "s3://lake" in prod, local data/test in test mode
    try:
        counts = publish_marts(
            con,
            "warehouse.public",
            lambda mart: gold_parquet_path(root, mart),
        )
    finally:
        try:
            con.execute("DETACH warehouse")
        except Exception:
            pass

    return MaterializeResult(
        metadata={
            "partition": safe_partition_key(context),
            **{f"rows_{mart}": count for mart, count in counts.items()},
        }
    )
