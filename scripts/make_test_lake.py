"""Build the deterministic local ``data/test/`` fixture for dbt's ``test`` target.

Usable both as a standalone script (``python scripts/make_test_lake.py``) and as
an importable helper for ``tests/conftest.py``, so the pytest fixture and the
dbt fast-feedback path cannot drift.
"""

from __future__ import annotations

import shutil
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.bronze import bronze_parquet_path, ensure_local_parent  # noqa: E402
from src.generator.generate import GeneratorConfig, generate_dataset  # noqa: E402

SAMPLE_LOAD_DATE = "2026-12-15"

GOLD_MARTS = [
    "dim_date",
    "dim_organization",
    "dim_user",
    "fact_mrr_daily",
    "fact_usage_daily",
    "fact_invoices",
    "fact_support",
]


def sample_generator_config() -> GeneratorConfig:
    """Deterministic sample config shared with the pytest suite."""
    return GeneratorConfig(
        seed=123,
        num_orgs=15,
        num_users=60,
        num_invoices=120,
        num_tickets=80,
        num_usage_events=3000,
        months=6,
        end_date=date(2026, 12, 15),
    )


def make_test_lake(root: Path, load_date: str, config: GeneratorConfig) -> dict:
    """(Re)build the local ``data/test`` lake fixture under ``root``.

    Writes bronze Parquet partitions to
    ``<root>/bronze/<table>/_load_date=<load_date>/data.parquet`` and creates
    the ``silver/<table>`` and ``gold/<mart>`` output directories so dbt's
    ``test`` target can run without prior pytest execution. Returns a dict with
    the same shape as the pytest ``local_lake`` fixture.
    """
    root = Path(root)
    root_posix = root.as_posix()
    dataset = generate_dataset(np.random.default_rng(config.seed), config)

    for layer in ("bronze", "silver", "gold"):
        shutil.rmtree(root / layer, ignore_errors=True)
    db_file = root / "saas_test.duckdb"
    for candidate in (db_file, Path(str(db_file) + ".wal")):
        if candidate.exists():
            candidate.unlink()

    silver_tables = list(dataset.keys())
    for layer, names in (("silver", silver_tables), ("gold", GOLD_MARTS)):
        for name in names:
            (root / layer / name).mkdir(parents=True, exist_ok=True)

    for table, df in dataset.items():
        out_df = df.copy()
        out_df["_load_date"] = pd.Timestamp(load_date)
        path = bronze_parquet_path(root_posix, table, load_date)
        ensure_local_parent(path)
        out_df.to_parquet(path, index=False)

    return {
        "root": root,
        "root_posix": root_posix,
        "load_date": load_date,
        "dataset": dataset,
        "config": config,
    }


def main() -> int:
    root = REPO_ROOT / "data" / "test"
    config = sample_generator_config()
    lake = make_test_lake(root, SAMPLE_LOAD_DATE, config)
    print(f"Wrote bronze Parquet fixture under {lake['root_posix']}/bronze:")
    for table in lake["dataset"]:
        print(f"  - {table}")
    print(f"Prepared output directories under {lake['root_posix']}:")
    print(f"  silver: {', '.join(lake['dataset'])}")
    print(f"  gold: {', '.join(GOLD_MARTS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
