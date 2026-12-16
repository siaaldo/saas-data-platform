"""Daily partition definition shared by bronze, dbt, and publish assets."""

from __future__ import annotations

import os

from dagster import DailyPartitionsDefinition

daily_partitions = DailyPartitionsDefinition(
    start_date=os.getenv("PARTITIONS_START_DATE", "2024-01-01")
)


def safe_partition_key(context) -> str:  # type: ignore[no-untyped-def]
    """Return the run partition key, falling back to LOAD_DATE when unpartitioned."""
    from src.settings import get_settings

    try:
        return context.partition_key
    except Exception:
        return get_settings().load_date.isoformat()
