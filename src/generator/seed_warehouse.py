"""Apply the warehouse DDL and populate/refresh dim_date.

CLI:
    python -m src.generator.seed_warehouse [--start YYYY-MM-DD] [--end YYYY-MM-DD]
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable

import psycopg

from src.publish import apply_sql_script
from src.settings import get_settings

REPO_ROOT = Path(__file__).resolve().parents[2]
WAREHOUSE_DDL = REPO_ROOT / "src" / "ddl" / "warehouse.sql"


def apply_warehouse_ddl(conn: psycopg.Connection) -> None:
    ddl = WAREHOUSE_DDL.read_text(encoding="utf-8")
    apply_sql_script(conn, ddl)


def date_rows(start_date: date, end_date: date) -> Iterable[tuple]:
    current = start_date
    while current <= end_date:
        dow = (current.weekday() + 1) % 7  # Postgres/DuckDB: Sunday = 0
        yield (
            current,
            current.year,
            (current.month - 1) // 3 + 1,
            current.month,
            current.day,
            dow,
            dow in (0, 6),
        )
        current += timedelta(days=1)


def populate_dim_date(conn: psycopg.Connection, start_date: date, end_date: date) -> int:
    rows = list(date_rows(start_date, end_date))
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO dim_date
                (date, year, quarter, month, day, day_of_week, is_weekend)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (date) DO NOTHING
            """,
            rows,
        )
    return len(rows)


def default_date_window(end_date: date, months_back: int = 24) -> tuple[date, date]:
    total_months = end_date.year * 12 + (end_date.month - 1) - months_back
    year, month_zero = divmod(total_months, 12)
    start = date(year, month_zero + 1, 1)
    return start, end_date


def seed_warehouse(
    dsn: str,
    start_date: date | None = None,
    end_date: date | None = None,
) -> int:
    settings = get_settings()
    end = end_date or settings.load_date
    if start_date is None:
        start, _ = default_date_window(end)
    else:
        start = start_date
    with psycopg.connect(dsn) as conn:
        apply_warehouse_ddl(conn)
        count = populate_dim_date(conn, start, end)
        conn.commit()
    return count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Initialize warehouse schema and dim_date")
    parser.add_argument("--start", type=date.fromisoformat, default=None)
    parser.add_argument("--end", type=date.fromisoformat, default=None)
    args = parser.parse_args(argv)

    settings = get_settings()
    count = seed_warehouse(settings.warehouse_dsn(), args.start, args.end)
    print(f"warehouse schema applied; dim_date rows processed: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
