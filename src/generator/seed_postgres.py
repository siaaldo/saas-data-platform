"""Seed the source PostgreSQL database with deterministic synthetic data.

CLI:
    python -m src.generator.seed_postgres [--seed 42] [--num-orgs 300]
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import psycopg

from src.generator.generate import GeneratorConfig, generate_dataset
from src.publish import apply_sql_script
from src.settings import get_settings

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_DDL = REPO_ROOT / "src" / "ddl" / "source.sql"

# Parent tables first for inserts; truncate uses CASCADE.
INSERT_ORDER = [
    "organizations",
    "users",
    "subscriptions",
    "invoices",
    "usage_events",
    "support_tickets",
]

COLUMNS = {
    "organizations": [
        "id", "name", "country", "plan_tier", "seats", "created_at", "updated_at",
    ],
    "users": [
        "id", "organization_id", "email", "full_name", "role", "status",
        "created_at", "last_active_at",
    ],
    "subscriptions": [
        "id", "organization_id", "plan_tier", "status", "mrr", "seats",
        "started_at", "ended_at", "trial_end_at",
    ],
    "invoices": [
        "id", "organization_id", "subscription_id", "number", "amount",
        "currency", "status", "issued_at", "due_at", "paid_at",
    ],
    "usage_events": [
        "id", "organization_id", "user_id", "feature", "event_type",
        "occurred_at", "payload",
    ],
    "support_tickets": [
        "id", "organization_id", "user_id", "subject", "priority", "status",
        "channel", "created_at", "first_response_at", "resolved_at",
        "satisfaction_score",
    ],
}


def _column_values(series: pd.Series) -> list[Any]:
    if pd.api.types.is_datetime64_any_dtype(series):
        return [None if pd.isna(v) else v.to_pydatetime() for v in series]
    if str(series.dtype) == "Int64":
        return [None if pd.isna(v) else int(v) for v in series]
    if pd.api.types.is_float_dtype(series):
        return [None if pd.isna(v) else float(v) for v in series]
    if pd.api.types.is_integer_dtype(series):
        return [int(v) for v in series]
    return [None if (v is None or (not isinstance(v, str) and pd.isna(v))) else v for v in series]


def copy_dataframe(conn: psycopg.Connection, table: str, df: pd.DataFrame) -> int:
    columns = COLUMNS[table]
    value_lists = [_column_values(df[col]) for col in columns]
    col_sql = ", ".join(columns)
    row_count = 0
    with conn.cursor() as cur:
        with cur.copy(f"COPY {table} ({col_sql}) FROM STDIN") as copy:
            for row in zip(*value_lists):
                copy.write_row(row)
                row_count += 1
    return row_count


def seed_source_database(
    dsn: str,
    config: GeneratorConfig | None = None,
) -> dict[str, int]:
    """Apply source DDL, truncate, and load generated data."""
    if config is None:
        settings = get_settings()
        config = GeneratorConfig(seed=settings.seed, num_orgs=settings.num_orgs)
    rng = np.random.default_rng(config.seed)
    dataset = generate_dataset(rng, config)

    ddl = SOURCE_DDL.read_text(encoding="utf-8")
    with psycopg.connect(dsn) as conn:
        apply_sql_script(conn, ddl)
        conn.execute(
            "TRUNCATE TABLE usage_events, support_tickets, invoices, "
            "subscriptions, users, organizations CASCADE"
        )
        counts: dict[str, int] = {}
        for table in INSERT_ORDER:
            counts[table] = copy_dataframe(conn, table, dataset[table])
        conn.commit()
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed the source Postgres database")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--num-orgs", type=int, default=None)
    args = parser.parse_args(argv)

    settings = get_settings()
    seed = args.seed if args.seed is not None else settings.seed
    num_orgs = args.num_orgs if args.num_orgs is not None else settings.num_orgs
    config = GeneratorConfig(seed=seed, num_orgs=num_orgs)
    counts = seed_source_database(settings.source_dsn(), config)
    for table, count in counts.items():
        print(f"loaded {table}: {count} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
