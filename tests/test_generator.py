"""Generator determinism, referential integrity, volume, and date bounds."""

from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

from src.generator.generate import (
    FEATURES,
    PLAN_TIERS,
    GeneratorConfig,
    generate_dataset,
)

TABLE_KEYS = [
    "organizations",
    "users",
    "subscriptions",
    "invoices",
    "usage_events",
    "support_tickets",
]


def _checksum(df: pd.DataFrame) -> str:
    payload = df.to_csv(index=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def test_determinism_same_seed_identical(sample_config: GeneratorConfig) -> None:
    first = generate_dataset(np.random.default_rng(sample_config.seed), sample_config)
    second = generate_dataset(np.random.default_rng(sample_config.seed), sample_config)
    assert set(first) == set(TABLE_KEYS)
    for table in TABLE_KEYS:
        assert len(first[table]) == len(second[table]), f"row count differs for {table}"
        assert list(first[table].columns) == list(second[table].columns)
        assert _checksum(first[table]) == _checksum(second[table]), f"checksum differs for {table}"


def test_determinism_different_seed_differs(sample_config: GeneratorConfig) -> None:
    first = generate_dataset(np.random.default_rng(sample_config.seed), sample_config)
    other_config = GeneratorConfig(
        seed=sample_config.seed + 1,
        num_orgs=sample_config.num_orgs,
        num_users=sample_config.num_users,
        num_invoices=sample_config.num_invoices,
        num_tickets=sample_config.num_tickets,
        num_usage_events=sample_config.num_usage_events,
        months=sample_config.months,
        end_date=sample_config.end_date,
    )
    second = generate_dataset(np.random.default_rng(other_config.seed), other_config)
    assert _checksum(first["organizations"]) != _checksum(second["organizations"])


def test_referential_integrity(sample_dataset: dict[str, pd.DataFrame]) -> None:
    orgs = set(sample_dataset["organizations"]["id"])
    users = sample_dataset["users"]
    subs = sample_dataset["subscriptions"]
    invoices = sample_dataset["invoices"]
    events = sample_dataset["usage_events"]
    tickets = sample_dataset["support_tickets"]

    assert set(users["organization_id"]).issubset(orgs)
    assert set(subs["organization_id"]).issubset(orgs)
    assert set(invoices["organization_id"]).issubset(orgs)
    assert set(invoices["subscription_id"]).issubset(set(subs["id"]))
    assert set(events["organization_id"]).issubset(orgs)
    assert set(events["user_id"]).issubset(set(users["id"]))
    assert set(tickets["organization_id"]).issubset(orgs)

    non_null_ticket_users = set(tickets["user_id"].dropna())
    assert non_null_ticket_users.issubset(set(users["id"]))

    # Usage event organization must match the user's organization.
    user_org = dict(zip(users["id"], users["organization_id"]))
    mismatches = [
        (int(uid), int(oid))
        for uid, oid in zip(events["user_id"], events["organization_id"])
        if user_org[int(uid)] != int(oid)
    ]
    assert not mismatches


def test_volume_thresholds_and_defaults(sample_config: GeneratorConfig, sample_dataset: dict[str, pd.DataFrame]) -> None:
    defaults = GeneratorConfig()
    assert defaults.num_orgs == 300
    assert defaults.num_users == 1500
    assert defaults.num_invoices == 5000
    assert defaults.num_tickets == 3000
    assert defaults.months == 18
    assert 500_000 <= defaults.effective_usage_events <= 1_000_000

    assert len(sample_dataset["organizations"]) == sample_config.num_orgs
    assert len(sample_dataset["users"]) == sample_config.num_users
    assert len(sample_dataset["invoices"]) == sample_config.num_invoices
    assert len(sample_dataset["support_tickets"]) == sample_config.num_tickets
    assert len(sample_dataset["usage_events"]) == sample_config.effective_usage_events

    for table in TABLE_KEYS:
        df = sample_dataset[table]
        assert len(df) > 0, f"{table} is empty"
        assert df["id"].notna().all(), f"null PK in {table}"
        assert df["id"].is_unique, f"duplicate PK in {table}"

    # Every organization has at least one user.
    orgs_with_users = set(sample_dataset["users"]["organization_id"])
    assert set(sample_dataset["organizations"]["id"]).issubset(orgs_with_users)
    # Every org has at least one subscription.
    assert set(sample_dataset["organizations"]["id"]).issubset(
        set(sample_dataset["subscriptions"]["organization_id"])
    )


def test_date_bounds_and_value_domains(sample_config: GeneratorConfig, sample_dataset: dict[str, pd.DataFrame]) -> None:
    end_dt = pd.Timestamp(sample_config.end_date, tz="UTC")
    window_start = end_dt - pd.DateOffset(months=sample_config.months)

    timestamp_columns = {
        "organizations": ["created_at", "updated_at"],
        "users": ["created_at", "last_active_at"],
        "subscriptions": ["started_at", "ended_at", "trial_end_at"],
        "invoices": ["issued_at", "paid_at"],
        "usage_events": ["occurred_at"],
        "support_tickets": ["created_at", "first_response_at", "resolved_at"],
    }
    for table, columns in timestamp_columns.items():
        df = sample_dataset[table]
        for col in columns:
            values = pd.to_datetime(df[col], utc=True).dropna()
            assert (values >= window_start).all(), f"{table}.{col} before window start"
            assert (values <= end_dt).all(), f"{table}.{col} after end date"

    invoices = sample_dataset["invoices"]
    assert (pd.to_datetime(invoices["due_at"], utc=True) >= pd.to_datetime(invoices["issued_at"], utc=True)).all()

    assert set(sample_dataset["organizations"]["plan_tier"]).issubset(set(PLAN_TIERS))
    assert set(sample_dataset["usage_events"]["feature"]).issubset(set(FEATURES))
    assert (sample_dataset["subscriptions"]["mrr"] >= 0).all()
    assert (sample_dataset["invoices"]["amount"] >= 0).all()
    scores = sample_dataset["support_tickets"]["satisfaction_score"].dropna()
    assert ((scores >= 1) & (scores <= 5)).all()
