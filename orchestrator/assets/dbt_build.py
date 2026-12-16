"""dbt build asset: bronze Parquet -> silver -> gold in MinIO."""

from __future__ import annotations

from dagster import MaterializeResult, asset

from orchestrator.assets.raw import (
    raw_invoices,
    raw_organizations,
    raw_subscriptions,
    raw_support_tickets,
    raw_usage_events,
    raw_users,
)
from orchestrator.partitions import daily_partitions, safe_partition_key


@asset(
    partitions_def=daily_partitions,
    deps=[
        raw_organizations,
        raw_users,
        raw_subscriptions,
        raw_invoices,
        raw_usage_events,
        raw_support_tickets,
    ],
    required_resource_keys={"dbt"},
    group_name="transform",
)
def dbt_build(context) -> MaterializeResult:
    """Run ``dbt build`` against the MinIO-backed ``duckdb`` target."""
    dbt = context.resources.dbt
    invocation = dbt.cli(["build", "--target", "duckdb"]).wait()
    if not invocation.is_successful():
        raise RuntimeError("dbt build failed; see Dagster logs for details")
    return MaterializeResult(
        metadata={
            "target": "duckdb",
            "partition": safe_partition_key(context),
        }
    )
