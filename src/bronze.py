"""Shared helpers for bronze Parquet ingestion.

The same SQL builder is used by the Dagster raw assets and by the local
idempotency test, so both exercise the exact same COPY statement.
"""

from __future__ import annotations

from pathlib import Path


BRONZE_TABLES = [
    "organizations",
    "users",
    "subscriptions",
    "invoices",
    "usage_events",
    "support_tickets",
]


def bronze_parquet_path(root: str, table: str, load_date: str) -> str:
    """Return ``<root>/bronze/<table>/_load_date=<date>/data.parquet``."""
    root = root.rstrip("/")
    return f"{root}/bronze/{table}/_load_date={load_date}/data.parquet"


def is_local_path(path: str) -> bool:
    return not (path.startswith("s3://") or path.startswith("http://") or path.startswith("https://"))


def ensure_local_parent(path: str) -> None:
    if is_local_path(path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)


def build_bronze_copy_sql(
    source_table: str,
    load_date: str,
    target_path: str,
    source_schema: str = "source",
) -> str:
    """Build an idempotent COPY of a source table partition to Parquet.

    Re-running for the same ``load_date`` overwrites the same partition file,
    so rows are never duplicated.
    """
    return (
        "COPY ("
        f"SELECT *, DATE '{load_date}' AS _load_date "
        f"FROM {source_schema}.{source_table}"
        f") TO '{target_path}' (FORMAT PARQUET, OVERWRITE_OR_IGNORE)"
    )
