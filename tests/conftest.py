"""Shared pytest fixtures for fast-feedback tests (no Postgres/MinIO needed)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from make_test_lake import (  # noqa: E402
    SAMPLE_LOAD_DATE,
    make_test_lake,
    sample_generator_config,
)
from src.generator.generate import GeneratorConfig, generate_dataset  # noqa: E402


@pytest.fixture
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture
def deterministic_rng() -> np.random.Generator:
    return np.random.default_rng(42)


@pytest.fixture
def sample_config() -> GeneratorConfig:
    return sample_generator_config()


@pytest.fixture
def sample_dataset(sample_config: GeneratorConfig) -> dict[str, pd.DataFrame]:
    return generate_dataset(np.random.default_rng(sample_config.seed), sample_config)


@pytest.fixture(scope="session")
def local_lake() -> dict:
    """Write deterministic bronze Parquet partitions into repo data/test/.

    Delegates to ``scripts/make_test_lake.make_test_lake`` so the pytest
    fixture and the standalone ``python scripts/make_test_lake.py`` entry point
    produce the exact same fixture.
    """
    return make_test_lake(
        REPO_ROOT / "data" / "test",
        SAMPLE_LOAD_DATE,
        sample_generator_config(),
    )
