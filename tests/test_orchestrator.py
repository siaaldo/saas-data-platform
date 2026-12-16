"""Offline proof of the daily partition / schedule / backfill wiring (no Docker)."""

from __future__ import annotations

from dagster import DailyPartitionsDefinition

from orchestrator import defs
from orchestrator.jobs import daily_etl
from orchestrator.partitions import daily_partitions


def test_daily_partitions_definition_and_keys() -> None:
    assert isinstance(daily_partitions, DailyPartitionsDefinition)
    keys = daily_partitions.get_partition_keys()
    assert len(keys) > 0
    assert "2026-12-15" in keys


def test_daily_etl_job_is_partitioned_and_registered() -> None:
    assert daily_etl.partitions_def is daily_partitions
    job = defs.get_job_def("daily_etl")
    assert job is not None
    assert job.partitions_def is daily_partitions


def test_daily_etl_schedule_is_registered() -> None:
    schedule = defs.get_schedule_def("daily_etl_schedule")
    assert schedule is not None


def test_all_daily_etl_assets_are_partitioned() -> None:
    from orchestrator.assets import ALL_ASSETS

    assert len(ALL_ASSETS) == 8
    for a in ALL_ASSETS:
        assert a.partitions_def is daily_partitions
