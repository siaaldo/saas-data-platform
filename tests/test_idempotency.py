"""Bronze Parquet layout and idempotent overwrite behavior (local DuckDB)."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from src.bronze import (
    BRONZE_TABLES,
    bronze_parquet_path,
    build_bronze_copy_sql,
    ensure_local_parent,
)


def _parquet_count(con: duckdb.DuckDBPyConnection, path: str) -> int:
    row = con.execute(f"SELECT count(*) FROM read_parquet('{path}')").fetchone()
    return int(row[0]) if row else 0


def test_bronze_layout_and_idempotent_copy(tmp_path: Path, sample_dataset: dict[str, pd.DataFrame]) -> None:
    root = tmp_path.as_posix()
    load_date = "2026-12-15"
    con = duckdb.connect(":memory:")
    con.execute("CREATE SCHEMA source")

    for table in BRONZE_TABLES:
        df = sample_dataset[table]
        con.register("_df", df)
        con.execute(f"CREATE TABLE source.{table} AS SELECT * FROM _df")
        con.unregister("_df")

        target = bronze_parquet_path(root, table, load_date)
        assert target == f"{root}/bronze/{table}/_load_date={load_date}/data.parquet"
        ensure_local_parent(target)
        sql = build_bronze_copy_sql(table, load_date, target)

        con.execute(sql)
        first_count = _parquet_count(con, target)
        assert first_count == len(df)

        # Re-running the exact same partition MUST overwrite, not duplicate.
        con.execute(sql)
        second_count = _parquet_count(con, target)
        assert second_count == first_count == len(df)

        distinct_load_dates = con.execute(
            f"SELECT DISTINCT _load_date FROM read_parquet('{target}')"
        ).fetchall()
        assert len(distinct_load_dates) == 1

        assert Path(target).exists()

    con.close()


def test_different_load_dates_create_separate_partitions(
    tmp_path: Path, sample_dataset: dict[str, pd.DataFrame]
) -> None:
    root = tmp_path.as_posix()
    df = sample_dataset["organizations"]
    con = duckdb.connect(":memory:")
    con.execute("CREATE SCHEMA source")
    con.register("_df", df)
    con.execute("CREATE TABLE source.organizations AS SELECT * FROM _df")
    con.unregister("_df")

    for load_date in ("2026-12-14", "2026-12-15"):
        target = bronze_parquet_path(root, "organizations", load_date)
        ensure_local_parent(target)
        con.execute(build_bronze_copy_sql("organizations", load_date, target))

    first = bronze_parquet_path(root, "organizations", "2026-12-14")
    second = bronze_parquet_path(root, "organizations", "2026-12-15")
    assert _parquet_count(con, first) == len(df)
    assert _parquet_count(con, second) == len(df)
    con.close()
