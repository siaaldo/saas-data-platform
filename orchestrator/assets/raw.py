"""Bronze ingestion assets: source Postgres tables -> Parquet snapshots."""

from __future__ import annotations

from dagster import asset

from orchestrator.partitions import daily_partitions, safe_partition_key
from src.bronze import (
    BRONZE_TABLES,
    bronze_parquet_path,
    build_bronze_copy_sql,
    ensure_local_parent,
)
from src.settings import get_settings


def _make_raw_asset(table: str):
    @asset(
        name=f"raw_{table}",
        partitions_def=daily_partitions,
        required_resource_keys={"duckdb"},
        group_name="bronze",
    )
    def _raw_asset(context) -> None:
        settings = get_settings()
        load_date = safe_partition_key(context)
        target = bronze_parquet_path(settings.bronze_root(), table, load_date)
        ensure_local_parent(target)
        con = context.resources.duckdb
        con.execute(build_bronze_copy_sql(table, load_date, target))
        context.add_output_metadata(
            {"table": table, "load_date": load_date, "path": target}
        )

    _raw_asset.__name__ = f"raw_{table}"
    return _raw_asset


raw_organizations = _make_raw_asset("organizations")
raw_users = _make_raw_asset("users")
raw_subscriptions = _make_raw_asset("subscriptions")
raw_invoices = _make_raw_asset("invoices")
raw_usage_events = _make_raw_asset("usage_events")
raw_support_tickets = _make_raw_asset("support_tickets")

RAW_ASSETS = [
    raw_organizations,
    raw_users,
    raw_subscriptions,
    raw_invoices,
    raw_usage_events,
    raw_support_tickets,
]

assert len(BRONZE_TABLES) == len(RAW_ASSETS)
