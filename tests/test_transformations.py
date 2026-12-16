"""Fast-feedback dbt + gold/silver quality checks against local Parquet fixtures."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import duckdb
import pytest

from src.publish import GOLD_MARTS, apply_sql_script, gold_parquet_path, publish_marts
from src.bronze import BRONZE_TABLES, bronze_parquet_path

REPO_ROOT = Path(__file__).resolve().parents[1]
DBT_DIR = REPO_ROOT / "dbt"
WAREHOUSE_DDL = REPO_ROOT / "src" / "ddl" / "warehouse.sql"

SILVER_TABLES = [
    "organizations",
    "users",
    "subscriptions",
    "invoices",
    "usage_events",
    "support_tickets",
]

GOLD_PRIMARY_KEYS = {
    "dim_date": ["date"],
    "dim_organization": ["organization_id"],
    "dim_user": ["user_id"],
    "fact_mrr_daily": ["organization_id", "date"],
    "fact_usage_daily": ["organization_id", "feature", "date"],
    "fact_invoices": ["invoice_id"],
    "fact_support": ["ticket_id"],
}


def _run_dbt(root: Path, args: list[str]) -> Any:
    from dbt.cli.main import dbtRunner

    db_path = (root / "saas_test.duckdb").as_posix()
    previous = os.environ.get("DBT_TEST_DB")
    os.environ["DBT_TEST_DB"] = db_path
    try:
        runner = dbtRunner()
        variables = json.dumps({"test_lake_root": root.as_posix()})
        full_args = list(args) + [
            "--target",
            "test",
            "--project-dir",
            str(DBT_DIR),
            "--profiles-dir",
            str(DBT_DIR),
            "--vars",
            variables,
        ]
        result = runner.invoke(full_args)
        return result
    finally:
        if previous is None:
            os.environ.pop("DBT_TEST_DB", None)
        else:
            os.environ["DBT_TEST_DB"] = previous


@pytest.fixture(scope="module")
def dbt_build_result(local_lake: dict) -> Any:
    return _run_dbt(local_lake["root"], ["build"])


def _silver_path(root: Path, table: str) -> str:
    return (root / "silver" / table / f"silver_{table}.parquet").as_posix()


def _gold_path(root: Path, mart: str) -> str:
    return (root / "gold" / mart / f"{mart}.parquet").as_posix()


def test_dbt_build_succeeds(dbt_build_result: Any) -> None:
    assert dbt_build_result.success, f"dbt build failed: {dbt_build_result.exception!r}"
    assert dbt_build_result.exception is None


def test_dbt_test_command_succeeds(local_lake: dict, dbt_build_result: Any) -> None:
    assert dbt_build_result.success
    result = _run_dbt(local_lake["root"], ["test"])
    assert result.success, f"dbt test failed: {result.exception!r}"


def test_gold_row_counts_nonzero(local_lake: dict, dbt_build_result: Any) -> None:
    assert dbt_build_result.success
    con = duckdb.connect(":memory:")
    try:
        for mart in GOLD_MARTS:
            path = _gold_path(local_lake["root"], mart)
            assert Path(path).exists(), f"missing gold mart file {path}"
            count = con.execute(f"SELECT count(*) FROM read_parquet('{path}')").fetchone()[0]
            assert int(count) > 0, f"gold mart {mart} is empty"
        for table in SILVER_TABLES:
            path = _silver_path(local_lake["root"], table)
            assert Path(path).exists(), f"missing silver file {path}"
            count = con.execute(f"SELECT count(*) FROM read_parquet('{path}')").fetchone()[0]
            assert int(count) > 0, f"silver model {table} is empty"
    finally:
        con.close()


def test_gold_primary_key_uniqueness(local_lake: dict, dbt_build_result: Any) -> None:
    assert dbt_build_result.success
    con = duckdb.connect(":memory:")
    try:
        for mart, keys in GOLD_PRIMARY_KEYS.items():
            path = _gold_path(local_lake["root"], mart)
            cols = ", ".join(keys)
            dupes = con.execute(
                f"SELECT count(*) FROM ("
                f"SELECT {cols}, count(*) AS c FROM read_parquet('{path}') "
                f"GROUP BY {cols} HAVING count(*) > 1)"
            ).fetchone()[0]
            assert int(dupes) == 0, f"{mart} has duplicate keys on {keys}"
    finally:
        con.close()


def test_gold_referential_integrity(local_lake: dict, dbt_build_result: Any) -> None:
    assert dbt_build_result.success
    root = local_lake["root"]
    con = duckdb.connect(":memory:")
    try:
        dim_org = _gold_path(root, "dim_organization")
        dim_user = _gold_path(root, "dim_user")
        dim_date = _gold_path(root, "dim_date")
        checks = [
            (
                "fact_mrr_daily.organization_id",
                _gold_path(root, "fact_mrr_daily"),
                "organization_id",
                dim_org,
                "organization_id",
            ),
            (
                "fact_usage_daily.organization_id",
                _gold_path(root, "fact_usage_daily"),
                "organization_id",
                dim_org,
                "organization_id",
            ),
            (
                "fact_invoices.organization_id",
                _gold_path(root, "fact_invoices"),
                "organization_id",
                dim_org,
                "organization_id",
            ),
            (
                "fact_support.organization_id",
                _gold_path(root, "fact_support"),
                "organization_id",
                dim_org,
                "organization_id",
            ),
            (
                "dim_user.organization_id",
                dim_user,
                "organization_id",
                dim_org,
                "organization_id",
            ),
            (
                "fact_support.user_id",
                _gold_path(root, "fact_support"),
                "user_id",
                dim_user,
                "user_id",
            ),
        ]
        for label, child_path, child_col, parent_path, parent_col in checks:
            violation = con.execute(
                f"SELECT count(*) FROM read_parquet('{child_path}') c "
                f"WHERE c.{child_col} IS NOT NULL AND c.{child_col} NOT IN ("
                f"SELECT {parent_col} FROM read_parquet('{parent_path}'))"
            ).fetchone()[0]
            assert int(violation) == 0, f"referential integrity failed for {label}"

        for mart in ["fact_mrr_daily", "fact_usage_daily"]:
            violation = con.execute(
                f"SELECT count(*) FROM read_parquet('{_gold_path(root, mart)}') f "
                f"WHERE f.date NOT IN (SELECT date FROM read_parquet('{dim_date}'))"
            ).fetchone()[0]
            assert int(violation) == 0, f"{mart}.date missing from dim_date"
    finally:
        con.close()


def test_mrr_reconciliation_matches_active_subscriptions(
    local_lake: dict, dbt_build_result: Any
) -> None:
    assert dbt_build_result.success
    root = local_lake["root"]
    subs_path = _silver_path(root, "subscriptions")
    fact_path = _gold_path(root, "fact_mrr_daily")
    con = duckdb.connect(":memory:")
    try:
        sql = f"""
        with
        subs as (
            select started_at, ended_at, mrr
            from read_parquet('{subs_path}')
            where status in ('active', 'past_due', 'canceled')
        ),
        bounds as (
            select cast(min(started_at) as date) as min_date,
                   cast(max(coalesce(ended_at, started_at)) as date) as max_date
            from subs
        ),
        spine as (
            select cast(
                timestamp '2000-01-01' + (cast(i as integer) * interval 1 day) as date
            ) as date
            from range(0, 36500) as t(i)
        ),
        dates as (
            select s.date
            from spine s, bounds b
            where s.date between b.min_date and b.max_date
        ),
        expected as (
            select d.date,
                   cast(coalesce(sum(s.mrr), 0) as decimal(18, 2)) as expected_mrr
            from dates d
            left join subs s
              on cast(s.started_at as date) <= d.date
             and (s.ended_at is null or d.date < cast(s.ended_at as date))
            group by d.date
        ),
        actual as (
            select date, cast(sum(mrr) as decimal(18, 2)) as actual_mrr
            from read_parquet('{fact_path}')
            group by date
        )
        select count(*)
        from expected e
        left join actual a on e.date = a.date
        where abs(e.expected_mrr - coalesce(a.actual_mrr, 0)) > 0.01
        """
        violations = con.execute(sql).fetchone()[0]
        assert int(violations) == 0, "MRR reconciliation failed vs active subscriptions"

        total = con.execute(
            f"SELECT coalesce(sum(mrr), 0) FROM read_parquet('{fact_path}')"
        ).fetchone()[0]
        assert total > 0
    finally:
        con.close()


def test_no_negative_amounts(local_lake: dict, dbt_build_result: Any) -> None:
    assert dbt_build_result.success
    root = local_lake["root"]
    con = duckdb.connect(":memory:")
    try:
        checks = [
            ("fact_invoices", "amount", ("amount < 0",)),
            ("fact_mrr_daily", "mrr", ("mrr < 0",)),
            ("fact_usage_daily", "event_count", ("event_count < 0",)),
            ("fact_usage_daily", "distinct_users", ("distinct_users < 0",)),
        ]
        for mart, col, where_parts in checks:
            path = _gold_path(root, mart)
            bad = con.execute(
                f"SELECT count(*) FROM read_parquet('{path}') WHERE {where_parts[0]}"
            ).fetchone()[0]
            assert int(bad) == 0, f"{mart}.{col} has negative values"
    finally:
        con.close()


def test_silver_dedupe_normalization_and_row_parity(
    local_lake: dict, dbt_build_result: Any
) -> None:
    assert dbt_build_result.success
    root = local_lake["root"]
    load_date = local_lake["load_date"]
    timestamp_columns = {
        "organizations": ["created_at", "updated_at"],
        "users": ["created_at", "last_active_at"],
        "subscriptions": ["started_at", "ended_at", "trial_end_at"],
        "invoices": ["issued_at", "due_at", "paid_at"],
        "usage_events": ["occurred_at"],
        "support_tickets": ["created_at", "first_response_at", "resolved_at"],
    }
    con = duckdb.connect(":memory:")
    try:
        for table in SILVER_TABLES:
            silver_path = _silver_path(root, table)
            bronze_path = bronze_parquet_path(root.as_posix(), table, load_date)
            silver_count = con.execute(
                f"SELECT count(*) FROM read_parquet('{silver_path}')"
            ).fetchone()[0]
            bronze_count = con.execute(
                f"SELECT count(*) FROM read_parquet('{bronze_path}')"
            ).fetchone()[0]
            assert int(silver_count) == int(bronze_count), f"row parity failed for {table}"

            describe = con.execute(
                f"DESCRIBE SELECT * FROM read_parquet('{silver_path}')"
            ).fetchall()
            column_types = {row[0]: row[1] for row in describe}
            for col in column_types:
                assert re.match(r"^[a-z][a-z0-9_]*$", col), f"{table}.{col} not snake_case"
            assert "_load_date" not in column_types
            assert "_rn" not in column_types
            for col in timestamp_columns[table]:
                assert column_types[col].upper() == "TIMESTAMP", (
                    f"{table}.{col} expected normalized TIMESTAMP, got {column_types[col]}"
                )

            dupes = con.execute(
                f"SELECT count(*) FROM (SELECT id, count(*) c FROM "
                f"read_parquet('{silver_path}') GROUP BY id HAVING count(*) > 1)"
            ).fetchone()[0]
            assert int(dupes) == 0, f"duplicate business keys in silver_{table}"
    finally:
        con.close()


def test_local_publish_row_counts_match_gold(
    tmp_path: Path, local_lake: dict, dbt_build_result: Any
) -> None:
    assert dbt_build_result.success
    root = local_lake["root"]
    warehouse_file = tmp_path / "warehouse.duckdb"
    warehouse_ddl = WAREHOUSE_DDL.read_text(encoding="utf-8")
    con = duckdb.connect(warehouse_file.as_posix())
    try:
        apply_sql_script(con, warehouse_ddl)
        counts = publish_marts(
            con,
            "warehouse.main",
            lambda mart: gold_parquet_path(root.as_posix(), mart),
        )
        for mart in GOLD_MARTS:
            expected = con.execute(
                f"SELECT count(*) FROM read_parquet('{_gold_path(root, mart)}')"
            ).fetchone()[0]
            actual = con.execute(
                f"SELECT count(*) FROM warehouse.main.{mart}"
            ).fetchone()[0]
            assert counts[mart] == int(expected) == int(actual), (
                f"publish count mismatch for {mart}: publish={counts[mart]} "
                f"expected={expected} actual={actual}"
            )
    finally:
        con.close()
