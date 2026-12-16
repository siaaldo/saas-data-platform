"""DuckDB and dbt resources for the Dagster orchestration layer."""

from __future__ import annotations

import duckdb
from dagster import resource

from src.settings import Settings, get_settings


def duckdb_path(layer: str, name: str) -> str:
    """Return the Parquet path for a layer artifact (S3 or local test dir)."""
    return get_settings().duckdb_path(layer, name)


def configure_s3(con: duckdb.DuckDBPyConnection, settings: Settings) -> None:
    con.execute("INSTALL httpfs")
    con.execute("LOAD httpfs")
    con.execute(f"SET s3_endpoint = '{settings.s3_endpoint}'")
    con.execute(f"SET s3_access_key_id = '{settings.minio_access_key}'")
    con.execute(f"SET s3_secret_access_key = '{settings.minio_secret_key}'")
    con.execute("SET s3_use_ssl = false")
    con.execute("SET s3_url_style = 'path'")
    con.execute("SET s3_region = 'us-east-1'")


def configure_duckdb(
    con: duckdb.DuckDBPyConnection,
    settings: Settings,
    attach_source: bool = True,
) -> duckdb.DuckDBPyConnection:
    """Install extensions, configure MinIO S3 access, and attach the source DB."""
    if not settings.is_test:
        configure_s3(con, settings)
    if attach_source:
        con.execute("INSTALL postgres")
        con.execute("LOAD postgres")
        con.execute(
            f"ATTACH '{settings.source_conninfo()}' AS source (TYPE POSTGRES, READ_ONLY)"
        )
    return con


@resource
def duckdb_resource(context) -> duckdb.DuckDBPyConnection:  # type: ignore[no-untyped-def]
    """Per-run DuckDB connection attached to source Postgres and MinIO."""
    settings = get_settings()
    con = duckdb.connect(":memory:")
    configure_duckdb(con, settings, attach_source=True)
    try:
        yield con
    finally:
        con.close()
