"""Dagster definitions entry point (python module: ``orchestrator``)."""

from __future__ import annotations

from pathlib import Path

from dagster import Definitions
from dagster_dbt import DbtCliResource

from orchestrator.assets import ALL_ASSETS
from orchestrator.jobs import daily_etl, daily_schedule
from orchestrator.resources import duckdb_resource

PROJECT_ROOT = Path(__file__).resolve().parent.parent

dbt_resource = DbtCliResource(
    project_dir=str(PROJECT_ROOT / "dbt"),
    profiles_dir=str(PROJECT_ROOT / "dbt"),
)

defs = Definitions(
    assets=ALL_ASSETS,
    resources={
        "duckdb": duckdb_resource,
        "dbt": dbt_resource,
    },
    schedules=[daily_schedule],
    jobs=[daily_etl],
)
