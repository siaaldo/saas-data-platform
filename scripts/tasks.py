"""Cross-platform task entrypoint mirroring every ``Makefile`` target.

The Makefile targets are thin wrappers around this script, so this module is the
single source of truth for the workflow commands. Run a task on any platform
without GNU Make::

    python scripts/tasks.py dbt-test
    python scripts/tasks.py test
    python scripts/tasks.py --list

Host/container split:

- Host-side tasks (``test``, ``dbt-test`` and its ``make_test_lake.py``
  pre-step) use ``sys.executable`` for Python and the host ``dbt`` on PATH; the
  ``dbt`` steps execute with ``cwd`` set to ``<repo>/dbt``.
- ``docker compose run --rm dagster ...`` tasks use literal command strings
  (``python``, ``pytest``, ``dagster``, ``dbt``) because those commands execute
  **inside the container**, not on the host.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import Callable

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DBT_DIR = REPO_ROOT / "dbt"

# All eight daily_etl assets (6 raw + dbt_build + publish_gold), all daily-partitioned.
ASSET_SELECTION = (
    "raw_organizations,raw_users,raw_subscriptions,raw_invoices,"
    "raw_usage_events,raw_support_tickets,dbt_build,publish_gold"
)
DEFAULT_PARTITION = os.getenv("LOAD_DATE", "2026-12-15")


def run(cmd: list[str], cwd: Path = REPO_ROOT) -> int:
    """Run ``cmd`` in ``cwd``, printing it first; return its exit code."""
    display = " ".join(str(part) for part in cmd)
    print(f"[tasks] (cwd={cwd}) $ {display}", flush=True)
    return subprocess.run(cmd, cwd=cwd, check=False).returncode


def _run_steps(steps: list[tuple[list[str], Path]]) -> int:
    """Run each ``(cmd, cwd)`` step in order, stopping at the first failure."""
    for cmd, cwd in steps:
        returncode = run(cmd, cwd=cwd)
        if returncode != 0:
            return returncode
    return 0


def task_up() -> int:
    return run(["docker", "compose", "up", "-d", "--wait"])


def task_down() -> int:
    return run(["docker", "compose", "down"])


def task_seed() -> int:
    return _run_steps(
        [
            (
                [
                    "docker",
                    "compose",
                    "run",
                    "--rm",
                    "dagster",
                    "python",
                    "-m",
                    "src.generator.seed_postgres",
                ],
                REPO_ROOT,
            ),
            (
                [
                    "docker",
                    "compose",
                    "run",
                    "--rm",
                    "dagster",
                    "python",
                    "-m",
                    "src.generator.seed_warehouse",
                ],
                REPO_ROOT,
            ),
        ]
    )


def task_run() -> int:
    return run(
        [
            "docker",
            "compose",
            "run",
            "--rm",
            "dagster",
            "dagster",
            "asset",
            "materialize",
            "-m",
            "orchestrator",
            "--select",
            ASSET_SELECTION,
            "--partition",
            DEFAULT_PARTITION,
        ]
    )


def task_test() -> int:
    return run([sys.executable, "-m", "pytest", "-q"])


def task_test_full() -> int:
    return run(["docker", "compose", "run", "--rm", "dagster", "pytest", "-q"])


def task_dbt_test() -> int:
    return _run_steps(
        [
            ([sys.executable, "scripts/make_test_lake.py"], REPO_ROOT),
            (["dbt", "deps"], DBT_DIR),
            (["dbt", "parse"], DBT_DIR),
            (["dbt", "build", "--target", "test"], DBT_DIR),
            (["dbt", "test", "--target", "test"], DBT_DIR),
        ]
    )


def task_metabase_setup() -> int:
    return run(
        [
            "docker",
            "compose",
            "run",
            "--rm",
            "dagster",
            "python",
            "scripts/setup_metabase.py",
        ]
    )


def task_logs() -> int:
    return run(["docker", "compose", "logs", "-f"])


TASKS: dict[str, Callable[[], int]] = {
    "up": task_up,
    "down": task_down,
    "seed": task_seed,
    "run": task_run,
    "test": task_test,
    "test-full": task_test_full,
    "dbt-test": task_dbt_test,
    "metabase-setup": task_metabase_setup,
    "logs": task_logs,
}

# One-line human-readable command for ``--list`` (matches the executed steps).
TASK_COMMANDS: dict[str, str] = {
    "up": "docker compose up -d --wait",
    "down": "docker compose down",
    "seed": (
        "docker compose run --rm dagster python -m src.generator.seed_postgres"
        " && docker compose run --rm dagster python -m src.generator.seed_warehouse"
    ),
    "run": (
        "docker compose run --rm dagster dagster asset materialize -m orchestrator "
        f"--select '{ASSET_SELECTION}' --partition {DEFAULT_PARTITION}"
    ),
    "test": "python -m pytest -q",
    "test-full": "docker compose run --rm dagster pytest -q",
    "dbt-test": (
        "python scripts/make_test_lake.py"
        " && (cd dbt && dbt deps && dbt parse"
        " && dbt build --target test && dbt test --target test)"
    ),
    "metabase-setup": (
        "docker compose run --rm dagster python scripts/setup_metabase.py"
    ),
    "logs": "docker compose logs -f",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tasks.py",
        description="Cross-platform task runner mirroring the Makefile targets.",
    )
    parser.add_argument(
        "task",
        nargs="?",
        choices=sorted(TASKS),
        help="Task to run (see --list).",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        dest="list_tasks",
        help="List all tasks and the command each runs, then exit.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.list_tasks:
        for name in TASKS:
            print(f"{name}: {TASK_COMMANDS[name]}")
        return 0
    if not args.task:
        parser.print_usage(sys.stderr)
        print("tasks.py: error: a task is required", file=sys.stderr)
        return 2
    return TASKS[args.task]()


if __name__ == "__main__":
    raise SystemExit(main())
