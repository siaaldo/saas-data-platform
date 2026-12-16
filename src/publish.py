"""Gold-to-warehouse publishing helpers shared by Dagster and local tests."""

from __future__ import annotations

from typing import Any, Callable

# Published in dependency-friendly order (dimensions first, then facts).
GOLD_MARTS: dict[str, list[str]] = {
    "dim_date": [
        "date", "year", "quarter", "month", "day", "day_of_week", "is_weekend",
    ],
    "dim_organization": [
        "organization_id", "name", "country", "plan_tier", "seats",
        "created_at", "updated_at",
    ],
    "dim_user": [
        "user_id", "organization_id", "email", "full_name", "role", "status",
        "created_at", "last_active_at",
    ],
    "fact_mrr_daily": [
        "organization_id", "date", "mrr", "plan_tier", "seats",
        "is_new", "is_churned",
    ],
    "fact_usage_daily": [
        "organization_id", "feature", "date", "event_count", "distinct_users",
    ],
    "fact_invoices": [
        "invoice_id", "organization_id", "subscription_id", "number", "amount",
        "currency", "status", "issued_at", "due_at", "paid_at", "issued_date",
        "is_paid",
    ],
    "fact_support": [
        "ticket_id", "organization_id", "user_id", "subject", "priority",
        "status", "channel", "created_at", "first_response_at", "resolved_at",
        "first_response_minutes", "resolution_minutes", "satisfaction_score",
    ],
}


def split_sql_statements(sql: str) -> list[str]:
    """Split a SQL script on top-level semicolons.

    Handles single-quoted literals, line comments, and PostgreSQL dollar-quoted
    blocks (``$$ ... $$``) such as ``DO $$ BEGIN ... END $$;``.
    """
    statements: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(sql)
    in_single = False
    in_line_comment = False
    dollar_tag: str | None = None

    while i < n:
        ch = sql[i]
        if in_line_comment:
            buf.append(ch)
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue
        if dollar_tag is not None:
            if sql.startswith(dollar_tag, i):
                buf.append(dollar_tag)
                i += len(dollar_tag)
                dollar_tag = None
                continue
            buf.append(ch)
            i += 1
            continue
        if in_single:
            buf.append(ch)
            if ch == "'":
                if i + 1 < n and sql[i + 1] == "'":
                    buf.append("'")
                    i += 2
                    continue
                in_single = False
            i += 1
            continue
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            in_line_comment = True
            buf.append("--")
            i += 2
            continue
        if ch == "'":
            in_single = True
            buf.append(ch)
            i += 1
            continue
        if ch == "$":
            j = i + 1
            while j < n and (sql[j].isalnum() or sql[j] == "_"):
                j += 1
            if j < n and sql[j] == "$":
                tag = sql[i : j + 1]
                dollar_tag = tag
                buf.append(tag)
                i = j + 1
                continue
        if ch == ";":
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1

    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def apply_sql_script(conn: Any, sql: str) -> None:
    """Execute every statement in a SQL script on a DB-API/duckdb connection."""
    for stmt in split_sql_statements(sql):
        conn.execute(stmt)


def gold_parquet_path(root: str, mart: str) -> str:
    return f"{root.rstrip('/')}/gold/{mart}/{mart}.parquet"


def publish_marts(
    con: Any,
    warehouse_alias: str,
    parquet_path_fn: Callable[[str], str],
) -> dict[str, int]:
    """Truncate-style load each gold mart Parquet into an attached warehouse.

    ``con`` is a DuckDB connection with ``warehouse_alias`` already attached.
    Returns row counts per mart.
    """
    counts: dict[str, int] = {}
    for mart, columns in GOLD_MARTS.items():
        path = parquet_path_fn(mart)
        col_list = ", ".join(columns)
        con.execute(f"DELETE FROM {warehouse_alias}.{mart}")
        con.execute(
            f"INSERT INTO {warehouse_alias}.{mart} ({col_list}) "
            f"SELECT {col_list} FROM read_parquet('{path}')"
        )
        row = con.execute(
            f"SELECT count(*) FROM {warehouse_alias}.{mart}"
        ).fetchone()
        counts[mart] = int(row[0]) if row else 0
    return counts
