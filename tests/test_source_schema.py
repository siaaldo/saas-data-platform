"""Static validation of source and warehouse DDL files."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_SQL = (REPO_ROOT / "src" / "ddl" / "source.sql").read_text(encoding="utf-8")
WAREHOUSE_SQL = (REPO_ROOT / "src" / "ddl" / "warehouse.sql").read_text(encoding="utf-8")


def _table_blocks(sql: str) -> dict[str, str]:
    pattern = re.compile(
        r"CREATE\s+TABLE(?:\s+IF\s+NOT\s+EXISTS)?\s+(\w+)\s*\((.*?)\)\s*;",
        re.IGNORECASE | re.DOTALL,
    )
    return {match.group(1): match.group(2) for match in pattern.finditer(sql)}


def test_source_schema_defines_six_tables() -> None:
    blocks = _table_blocks(SOURCE_SQL)
    assert set(blocks) == {
        "organizations",
        "users",
        "subscriptions",
        "invoices",
        "usage_events",
        "support_tickets",
    }


def test_source_schema_enums() -> None:
    expected_enums = {
        "plan_tier": ["starter", "growth", "business", "enterprise"],
        "user_role": ["owner", "admin", "member", "viewer"],
        "user_status": ["active", "invited", "disabled"],
        "subscription_status": ["trialing", "active", "past_due", "canceled"],
        "invoice_status": ["open", "paid", "overdue", "void"],
        "feature_type": ["dashboard", "reports", "api", "integrations", "alerts", "collaboration"],
        "ticket_priority": ["low", "medium", "high", "urgent"],
        "ticket_status": ["open", "pending", "resolved", "closed"],
        "ticket_channel": ["email", "chat", "phone"],
    }
    for enum_name, values in expected_enums.items():
        assert re.search(
            rf"CREATE\s+TYPE\s+{enum_name}\s+AS\s+ENUM\s*\(", SOURCE_SQL, re.IGNORECASE
        ), f"missing enum type {enum_name}"
        for value in values:
            assert f"'{value}'" in SOURCE_SQL, f"missing enum value {value}"


def test_source_schema_columns() -> None:
    blocks = _table_blocks(SOURCE_SQL)
    expected_columns = {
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
    for table, columns in expected_columns.items():
        block = blocks[table]
        for col in columns:
            assert re.search(rf"\b{col}\b", block), f"{table} missing column {col}"
        assert re.search(r"\bPRIMARY\s+KEY\b", block, re.IGNORECASE), f"{table} missing PK"


def test_source_schema_foreign_keys() -> None:
    blocks = _table_blocks(SOURCE_SQL)
    assert re.search(r"REFERENCES\s+organizations\s*\(\s*id\s*\)", blocks["users"], re.I)
    assert re.search(r"REFERENCES\s+organizations\s*\(\s*id\s*\)", blocks["subscriptions"], re.I)
    assert re.search(r"REFERENCES\s+organizations\s*\(\s*id\s*\)", blocks["invoices"], re.I)
    assert re.search(r"REFERENCES\s+subscriptions\s*\(\s*id\s*\)", blocks["invoices"], re.I)
    assert re.search(r"REFERENCES\s+organizations\s*\(\s*id\s*\)", blocks["usage_events"], re.I)
    assert re.search(r"REFERENCES\s+users\s*\(\s*id\s*\)", blocks["usage_events"], re.I)
    assert re.search(r"REFERENCES\s+organizations\s*\(\s*id\s*\)", blocks["support_tickets"], re.I)
    assert re.search(r"REFERENCES\s+users\s*\(\s*id\s*\)", blocks["support_tickets"], re.I)


def test_source_schema_indexes_and_jsonb() -> None:
    assert re.search(
        r"CREATE\s+INDEX\s+IF\s+NOT\s+EXISTS\s+\w+\s+ON\s+usage_events\s*\(\s*occurred_at\s*\)",
        SOURCE_SQL,
        re.I,
    )
    assert re.search(
        r"CREATE\s+INDEX\s+IF\s+NOT\s+EXISTS\s+\w+\s+ON\s+usage_events\s*\(\s*organization_id\s*,\s*feature\s*,\s*occurred_at\s*\)",
        SOURCE_SQL,
        re.I,
    )
    assert re.search(r"\bpayload\s+JSONB\b", SOURCE_SQL, re.I)
    assert re.search(r"UNIQUE", SOURCE_SQL, re.I)
    assert re.search(r"CHECK\s*\(\s*satisfaction_score", SOURCE_SQL, re.I | re.S)


def test_warehouse_schema_defines_gold_tables() -> None:
    blocks = _table_blocks(WAREHOUSE_SQL)
    expected_columns = {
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
            "organization_id", "date", "mrr", "plan_tier", "seats", "is_new", "is_churned",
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
    assert set(blocks) == set(expected_columns)
    for table, columns in expected_columns.items():
        block = blocks[table]
        for col in columns:
            assert re.search(rf"\b{col}\b", block), f"{table} missing column {col}"
        assert re.search(r"\bPRIMARY\s+KEY\b", block, re.IGNORECASE), f"{table} missing PK"
