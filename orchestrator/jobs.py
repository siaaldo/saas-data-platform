"""Jobs and schedules for the daily ELT pipeline."""

from __future__ import annotations

from dagster import (
    AssetSelection,
    build_schedule_from_partitioned_job,
    define_asset_job,
)

from orchestrator.assets import ALL_ASSETS
from orchestrator.partitions import daily_partitions

daily_etl = define_asset_job(
    name="daily_etl",
    selection=AssetSelection.assets(*ALL_ASSETS),
    partitions_def=daily_partitions,
    description="Raw snapshots -> dbt silver/gold -> publish gold marts to warehouse-db.",
)

daily_schedule = build_schedule_from_partitioned_job(
    daily_etl,
    name="daily_etl_schedule",
)
