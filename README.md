# Local SaaS Data Platform (Portfolio MVP)

A local-only, portfolio-grade data engineering project that mimics how a small SaaS
company runs its data stack in production: a multi-feature OLTP Postgres database, a
Dagster-orchestrated ingestion pipeline writing Apache Parquet to a MinIO-compatible object store (Silo), dbt
transformations building a star-schema warehouse, a Postgres serving layer, and
Metabase dashboards on top — all on a single laptop with Docker.

**No cloud account, no paid service, and no cloud credentials are required.** The stack
runs fully offline after the initial Docker image pull.

## Architecture

```text
                     +----------------------+
                     |  Postgres source-db  |   (simulated SaaS OLTP, 6 tables)
                     +----------+-----------+
                                | DuckDB postgres extension
                                v
+----------------+     +----------------------+     +----------------------+
|  Silo (S3)     |<--->|  Dagster + DuckDB    |<--->|  dbt-core +          |
|  bronze/       |     |  daily_etl job       |     |  dbt-duckdb          |
|  silver/       |     |  raw -> dbt -> pub   |     |  external models     |
|  gold/         |     +----------+-----------+     +----------------------+
+----------------+                |
                                  | DuckDB postgres extension (truncate/insert)
                                  v
                     +----------------------+
                     | Postgres warehouse-db|   (gold star schema)
                     +----------+-----------+
                                | Metabase Postgres connector
                                v
                     +----------------------+
                     |      Metabase        |   4 dashboards
                     +----------------------+
```

Data flow: **bronze** raw daily snapshots in `s3://lake/bronze/<table>/_load_date=<date>/data.parquet`
→ **silver** deduplicated/typed/UTC-normalized Parquet → **gold** star-schema Parquet
→ **warehouse-db** serving tables → **Metabase** dashboards.

## Cloud mapping (portfolio story)

| Local component | Role | Cloud equivalent |
| --- | --- | --- |
| PostgreSQL `source-db` | Simulated SaaS production OLTP database (multi-feature app) | RDS / Cloud SQL |
| Silo (image `pgsty/silo`) | MinIO-compatible S3 object storage holding Parquet (bronze/silver/gold) | AWS S3 / Google Cloud Storage |
| DuckDB (embedded in Dagster container) | Single analytical compute engine for EL + T + publish | Snowflake / BigQuery / Athena |
| Dagster | Orchestration: assets, partitions, schedules, backfills | Airflow (MWAA/Composer) / Dagster Cloud |
| dbt-core + dbt-duckdb | Transformation modeling + data-quality tests | dbt Cloud |
| PostgreSQL `warehouse-db` | Serving layer Metabase queries (gold star schema) | Redshift / BigQuery / Snowflake |
| Metabase | Business intelligence / dashboards | Metabase Cloud / Looker / Tableau |

> Note: the object store is **PGSTY Silo**, a community-maintained fork of MinIO (image
> `pgsty/silo`), not the discontinued official `minio/minio` image. It is S3/MinIO
> protocol-compatible and preserves `MINIO_*` configuration.

## Repository layout

```text
src/
  settings.py              Environment-driven settings (local defaults only)
  bronze.py                Shared bronze COPY SQL and partition path helpers
  publish.py               Gold -> warehouse truncate/insert helpers
  ddl/source.sql           Source OLTP schema (6 tables, enums, FKs, indexes)
  ddl/warehouse.sql        Warehouse serving schema (gold marts)
  generator/generate.py    Deterministic synthetic data generator (~18 months, ~540k usage events)
  generator/seed_postgres.py
  generator/seed_warehouse.py
orchestrator/
  __init__.py              Dagster Definitions (assets, resources, job, schedule)
  resources.py             DuckDB resource (Postgres + MinIO S3 settings)
  partitions.py            DailyPartitionsDefinition
  assets/raw.py            6 bronze assets (daily partitioned, idempotent)
  assets/dbt_build.py      dbt build asset (duckdb target)
  assets/publish.py        Gold -> warehouse-db publish asset
  jobs.py                  daily_etl job + daily_etl_schedule
dbt/
  dbt_project.yml, profiles.yml
  macros/                  lake paths, dedup_by_key, utc_normalize
  models/silver/           6 silver models (external Parquet)
  models/gold/             7 gold marts (star schema; fact_usage_daily incremental)
  models/schema.yml        Generic dbt tests
  tests/                   MRR reconciliation + custom generic tests
scripts/setup_metabase.py  Idempotent Metabase REST provisioning (DB, cards, dashboards)
tests/                     Fast-feedback pytest suite (no full stack required)
docker-compose.yml         source-db, warehouse-db, minio, minio-init, dagster, metabase
```

## Quickstart (local-only)

Prerequisites: Docker Desktop 27+ with WSL2 backend and ~8 GB of memory available to
Docker. No cloud credentials are needed.

```bash
cp .env.example .env
docker compose up -d --wait

# Seed the simulated SaaS source database (~18 months of deterministic data)
docker compose run --rm dagster python -m src.generator.seed_postgres

# Initialize the warehouse schema + dim_date
docker compose run --rm dagster python -m src.generator.seed_warehouse

# Materialize the full daily_etl pipeline for one partition (bronze -> dbt silver/gold -> publish to warehouse-db)
docker compose run --rm dagster dagster asset materialize -m orchestrator --select 'raw_organizations,raw_users,raw_subscriptions,raw_invoices,raw_usage_events,raw_support_tickets,dbt_build,publish_gold' --partition 2026-12-15

# Build the 4 Metabase dashboards via REST API
docker compose run --rm dagster python scripts/setup_metabase.py
```

The `dagster asset materialize` command runs synchronously in a single run and
materializes all eight daily-partitioned assets end-to-end.

Then open:

- Dagster UI: <http://localhost:3000> (assets green, asset graph, partitions/backfills)
- Metabase: <http://localhost:3001> (4 dashboards render data)
- Silo console (MinIO-compatible): <http://localhost:9001> (bucket `lake`, `bronze/`, `silver/`, `gold/`)

Make shortcuts (GNU Make is optional — on Windows without Make, use the
cross-platform equivalent `python scripts/tasks.py <task>` for any `make <task>`
below):

| Target | Command | Cross-platform equivalent |
| --- | --- | --- |
| `make up` | `docker compose up -d --wait` | `python scripts/tasks.py up` |
| `make down` | `docker compose down` | `python scripts/tasks.py down` |
| `make seed` | seed source DB + warehouse schema/dim_date | `python scripts/tasks.py seed` |
| `make run` | materialize all 8 `daily_etl` assets for one partition | `python scripts/tasks.py run` |
| `make test` | fast-feedback pytest suite on host | `python scripts/tasks.py test` |
| `make test-full` | pytest inside the Dagster container | `python scripts/tasks.py test-full` |
| `make dbt-test` | `python scripts/make_test_lake.py` then `dbt deps/parse/build/test --target test` from `dbt/` | `python scripts/tasks.py dbt-test` |
| `make metabase-setup` | provision Metabase dashboards via API | `python scripts/tasks.py metabase-setup` |
| `make logs` | follow compose logs | `python scripts/tasks.py logs` |

### Backfill and schedule

Synchronous single-run materialization (canonical, runs inline in the `docker compose run`
container):

```bash
docker compose run --rm dagster dagster asset materialize -m orchestrator --select 'raw_organizations,raw_users,raw_subscriptions,raw_invoices,raw_usage_events,raw_support_tickets,dbt_build,publish_gold' --partition 2026-12-15
```

Inspect schedules and submit an asynchronous backfill:

```bash
docker compose run --rm dagster dagster schedule list -m orchestrator
docker compose run --rm dagster dagster job backfill -m orchestrator -j daily_etl --partitions 2026-12-15 --noprompt
docker compose run --rm dagster dagster run list
```

`daily_etl` is a partitioned asset job, so backfills use `dagster job backfill` with
`--partitions <YYYY-MM-DD>` (or `--from`/`--to` for a range, `--all` for every partition) and
`--noprompt` to skip the confirmation prompt.

The backfill is an **asynchronous** submission executed by the healthy `dagster dev` daemon;
its completion must be confirmed with `dagster run list` (wait until the `daily_etl` run for
the partition reports `SUCCESS`).

The six bronze assets, `dbt_build`, and `publish_gold` are daily partitioned. Re-running a
date overwrites `bronze/<table>/_load_date=<date>/data.parquet`, so backfills are
idempotent and `dbt build`/publish recompute downstream marts deterministically.

## Dashboards

Four Metabase dashboards are created by `scripts/setup_metabase.py`:

1. **SaaS KPI Overview** — current MRR, active users (DAU/WAU/MAU), churn rate, net MRR growth.
2. **Revenue & Billing** — MRR trend, invoiced vs collected vs overdue, plan-tier mix, overdue invoices.
3. **Feature Adoption & Engagement** — usage by feature over time, top features, DAU/MAU ratio, adoption by plan tier.
4. **Support & Customer Health** — ticket volume by priority/status, average first-response and resolution time, CSAT, at-risk accounts.

The script is idempotent, archives Metabase's built-in sample dashboard (`E-commerce Insights`), and verifies that exactly the four required dashboards exist with four cards each before exiting 0.

## Testing

Fast-feedback gates run without Postgres/MinIO using local `data/test/` DuckDB + Parquet
fixtures:

```bash
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt   # Windows
python scripts/make_test_lake.py
pytest -q
cd dbt && dbt deps && dbt parse && dbt build --target test && dbt test --target test
docker compose config --quiet
```

One-command equivalents (work on any platform, no GNU Make required):

```bash
python scripts/tasks.py test
python scripts/tasks.py dbt-test
```

- `tests/test_generator.py` — determinism, referential integrity, volume thresholds, date bounds.
- `tests/test_transformations.py` — runs `dbt build/test --target test`, checks gold uniqueness/referential integrity/MRR reconciliation, silver dedupe + UTC normalization + row parity, and local publish row-count parity.
- `tests/test_idempotency.py` — bronze partition layout and overwrite idempotency.
- `tests/test_source_schema.py` — static validation of `source.sql` and `warehouse.sql`.
- `dbt test` includes generic tests (`unique`, `not_null`, `relationships`, `accepted_values`, range/non-negative/composite-unique) plus `assert_mrr_reconciliation`.

Full-stack verification (after `docker compose up -d --wait` and seeding):

```bash
docker compose run --rm dagster pytest -q
docker compose run --rm dagster dbt build --project-dir dbt --profiles-dir dbt --target duckdb
docker compose config --quiet
```

The dbt command runs the silver/gold models *and* their tests (including
`assert_mrr_reconciliation`) against MinIO in a single process, because the
`duckdb` target is in-memory; `--project-dir dbt --profiles-dir dbt` resolve to
`/app/dbt` inside the Dagster image.

## Resource footprint (16 GB laptop)

Total container memory budget is ~6 GB, comfortably under an ~8 GB Docker budget:

| Service | `mem_limit` | Host port |
| --- | --- | --- |
| `source-db` | 512 MB | `5433` |
| `warehouse-db` | 512 MB | `5434` |
| `minio` | 1 GB | `9000` (API), `9001` (console) |
| `dagster` | 2 GB | `3000` |
| `metabase` | 2 GB | `3001` |

Set Docker Desktop's WSL2 memory budget in `%UserProfile%\.wslconfig`:

```ini
[wsl2]
memory=8GB
```

## Offline behavior

- After images are pulled once (`postgres:16-alpine`, `pgsty/silo`,
  `metabase/metabase`, and the `python:3.12-slim`-based Dagster image), the running stack
  performs no network calls.
- All data, storage, orchestration, warehouse, and BI traffic stays on the local Docker
  network or host loopback ports.
- Configuration in `.env.example` contains only local values; there are no cloud provider
  keys, buckets, endpoints, or credentials anywhere in the stack.

## Troubleshooting

- **`docker compose up --wait` times out on Metabase** — Metabase is JVM-based and can need
  60–90 seconds on first start; check `docker compose logs metabase`.
- **Silo/MinIO service healthcheck fails** — the `minio` service uses the native
  `silo healthcheck ready` probe; confirm port `9000` is free and `MINIO_ROOT_USER` /
  `MINIO_ROOT_PASSWORD` match between `minio` and `minio-init`.
- **`setup_metabase.py` can't reach Metabase** — when run inside the Dagster container the
  script uses `METABASE_URL=http://metabase:3000`; when run on the host it defaults to
  `http://localhost:3001`. Wait for `http://localhost:3001/api/health`.
- **dbt tests fail locally** — run `python scripts/make_test_lake.py` to write the
  deterministic bronze Parquet fixture under `data/test/bronze/...` and create the
  `data/test/silver/` and `data/test/gold/` output directories used by
  `dbt build --target test` (run from `dbt/` or via `make dbt-test`). The pytest
  `local_lake` fixture delegates to the same helper.
- **`make` is not installed (Windows)** — GNU Make is not required. Use
  `python scripts/tasks.py <task>` in place of `make <task>` (for example
  `python scripts/tasks.py dbt-test` or `python scripts/tasks.py test`); run
  `python scripts/tasks.py --list` to see all tasks.
- **Host Python 3.13 install issues** — the Docker image pins `python:3.12-slim`; on a 3.13
  host, pip resolves `dbt-core>=1.10` inside the `~=1.9` range. If host install still
  fails, run the fast-feedback tests inside the Dagster container with `make test-full`.
- **Host `dagster schedule list` fails** — the command requires a `DAGSTER_HOME` instance.
  Run it inside the container (`docker compose run --rm dagster dagster schedule list -m orchestrator`)
  or set a temporary `DAGSTER_HOME` on the host first.
- **dbt/pytest file-lock errors (`saas_test.duckdb` is locked)** — the fast-feedback steps
  (`pytest -q`, `python scripts/tasks.py dbt-test`) share the file-backed
  `data/test/saas_test.duckdb`; DuckDB locks it exclusively on Windows, so run them
  **serially** and never concurrently.
- **Port conflicts** — host ports were chosen to avoid common clashes (`5433`, `5434`,
  `9000`, `9001`, `3000`, `3001`); edit `docker-compose.yml` if needed.
- **Reset everything** — `docker compose down -v` removes Postgres, MinIO, and Dagster
  volumes; re-run the quickstart commands.
