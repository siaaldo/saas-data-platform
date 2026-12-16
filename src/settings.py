"""Environment-driven settings for the local SaaS data platform.

All defaults are local-only values for the Docker Compose stack. Tests set
``ENV=test`` (``is_test``) to switch DuckDB/Parquet paths between local
``data/test/`` and the MinIO ``s3://lake/...`` layout.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return int(raw)


def _env_date(name: str, default: str) -> date:
    raw = os.getenv(name) or default
    return date.fromisoformat(raw)


@dataclass(frozen=True)
class Settings:
    source_host: str = "localhost"
    source_port: int = 5433
    source_db: str = "saas_source"
    source_user: str = "saas"
    source_password: str = "saas_password"

    warehouse_host: str = "localhost"
    warehouse_port: int = 5434
    warehouse_db: str = "saas_warehouse"
    warehouse_user: str = "saas"
    warehouse_password: str = "saas_password"

    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "lake"

    metabase_url: str = "http://localhost:3001"
    metabase_admin_email: str = "admin@local.test"
    metabase_admin_password: str = "local_admin_password123"

    load_date: date = date(2026, 12, 15)
    seed: int = 42
    num_orgs: int = 300
    env: str = "prod"
    test_root: str = "data/test"

    @property
    def is_test(self) -> bool:
        return self.env.lower() in {"test", "local-test", "ci"}

    @property
    def s3_endpoint(self) -> str:
        """Endpoint used from the Dagster/DuckDB container."""
        return self.minio_endpoint

    def source_conninfo(self) -> str:
        return (
            f"host={self.source_host} port={self.source_port} "
            f"dbname={self.source_db} user={self.source_user} "
            f"password={self.source_password}"
        )

    def warehouse_conninfo(self) -> str:
        return (
            f"host={self.warehouse_host} port={self.warehouse_port} "
            f"dbname={self.warehouse_db} user={self.warehouse_user} "
            f"password={self.warehouse_password}"
        )

    def source_dsn(self) -> str:
        return (
            f"postgresql://{self.source_user}:{self.source_password}@"
            f"{self.source_host}:{self.source_port}/{self.source_db}"
        )

    def warehouse_dsn(self) -> str:
        return (
            f"postgresql://{self.warehouse_user}:{self.warehouse_password}@"
            f"{self.warehouse_host}:{self.warehouse_port}/{self.warehouse_db}"
        )

    def test_root_path(self) -> Path:
        return Path(self.test_root)

    def duckdb_path(self, layer: str, name: str) -> str:
        """Return the Parquet path for a layer artifact.

        In test mode this is a local ``data/test/<layer>/<name>/<name>.parquet``
        path; otherwise it is ``s3://<bucket>/<layer>/<name>/<name>.parquet``.
        """
        if self.is_test:
            return str(self.test_root_path() / layer / name / f"{name}.parquet")
        return f"s3://{self.minio_bucket}/{layer}/{name}/{name}.parquet"

    def bronze_root(self) -> str:
        if self.is_test:
            return str(self.test_root_path())
        return f"s3://{self.minio_bucket}"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            source_host=os.getenv("SOURCE_DB_HOST", "localhost"),
            source_port=_env_int("SOURCE_DB_PORT", 5433),
            source_db=os.getenv("SOURCE_DB_NAME", "saas_source"),
            source_user=os.getenv("SOURCE_DB_USER", "saas"),
            source_password=os.getenv("SOURCE_DB_PASSWORD", "saas_password"),
            warehouse_host=os.getenv("WAREHOUSE_DB_HOST", "localhost"),
            warehouse_port=_env_int("WAREHOUSE_DB_PORT", 5434),
            warehouse_db=os.getenv("WAREHOUSE_DB_NAME", "saas_warehouse"),
            warehouse_user=os.getenv("WAREHOUSE_DB_USER", "saas"),
            warehouse_password=os.getenv("WAREHOUSE_DB_PASSWORD", "saas_password"),
            minio_endpoint=os.getenv("MINIO_ENDPOINT", "localhost:9000"),
            minio_access_key=os.getenv("MINIO_ACCESS_KEY", "minioadmin"),
            minio_secret_key=os.getenv("MINIO_SECRET_KEY", "minioadmin"),
            minio_bucket=os.getenv("MINIO_BUCKET", "lake"),
            metabase_url=os.getenv("METABASE_URL", "http://localhost:3001"),
            metabase_admin_email=os.getenv("METABASE_ADMIN_EMAIL", "admin@local.test"),
            metabase_admin_password=os.getenv(
                "METABASE_ADMIN_PASSWORD", "local_admin_password123"
            ),
            load_date=_env_date("LOAD_DATE", "2026-12-15"),
            seed=_env_int("SEED", 42),
            num_orgs=_env_int("NUM_ORGS", 300),
            env=os.getenv("ENV", "prod"),
            test_root=os.getenv("DATA_TEST_DIR", "data/test"),
        )


def get_settings() -> Settings:
    """Load settings from the current environment."""
    return Settings.from_env()
