"""Deterministic synthetic SaaS OLTP dataset generator.

``generate_dataset(rng, config)`` is a pure function: given a seeded
``numpy.random.Generator`` and a ``GeneratorConfig`` it returns six pandas
DataFrames matching ``src/ddl/source.sql``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

PLAN_TIERS = ["starter", "growth", "business", "enterprise"]
PLAN_TIER_WEIGHTS = [0.35, 0.35, 0.20, 0.10]
PLAN_PRICE_PER_SEAT = {
    "starter": 12.0,
    "growth": 18.0,
    "business": 25.0,
    "enterprise": 35.0,
}
PLAN_SEATS = {
    "starter": (3, 10),
    "growth": (10, 50),
    "business": (50, 200),
    "enterprise": (200, 1000),
}
FEATURES = ["dashboard", "reports", "api", "integrations", "alerts", "collaboration"]
FEATURE_MIX = {
    "starter": [0.35, 0.20, 0.10, 0.05, 0.15, 0.15],
    "growth": [0.28, 0.20, 0.16, 0.12, 0.12, 0.12],
    "business": [0.22, 0.18, 0.22, 0.18, 0.10, 0.10],
    "enterprise": [0.18, 0.15, 0.27, 0.22, 0.08, 0.10],
}
PLAN_USAGE_FACTOR = {"starter": 1.0, "growth": 1.5, "business": 2.2, "enterprise": 3.2}
COUNTRIES = [
    "United States",
    "United Kingdom",
    "Germany",
    "France",
    "Canada",
    "Australia",
    "Netherlands",
    "Spain",
    "Brazil",
    "India",
    "Japan",
    "Singapore",
]
FIRST_NAMES = [
    "Alex", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Avery", "Quinn",
    "Sam", "Jamie", "Robin", "Drew", "Cameron", "Skyler", "Reese", "Dakota",
]
LAST_NAMES = [
    "Patel", "Smith", "Garcia", "Kim", "Muller", "Dubois", "Silva", "Tanaka",
    "Nguyen", "Brown", "Wilson", "Lopez", "Rossi", "Kowalski", "Hansen", "Costa",
]
ORG_PREFIXES = [
    "Northwind", "Acme", "Globex", "Initech", "Umbrella", "Stark", "Wayne",
    "Hooli", "Pied Piper", "Soylent", "Vehement", "Massive", "Dynamic", "Aperture",
    "Blue", "Green", "Summit", "Riverside", "Harbor", "Bright",
]
ORG_SUFFIXES = [
    "Labs", "Analytics", "Cloud", "Systems", "Logistics", "Health", "Retail",
    "Finance", "Studio", "Works", "Media", "Energy", "Robotics", "Foods",
]
TICKET_SUBJECTS = [
    "Dashboard widgets fail to render",
    "API rate limit question",
    "Export to CSV is slow",
    "Integration webhook retries",
    "Alert notification not delivered",
    "Collaboration invite issue",
    "Reports schedule timezone problem",
    "Billing invoice mismatch",
]
TICKET_PRIORITIES = ["low", "medium", "high", "urgent"]
TICKET_PRIORITY_WEIGHTS = [0.35, 0.40, 0.18, 0.07]
TICKET_STATUSES = ["open", "pending", "resolved", "closed"]
TICKET_STATUS_WEIGHTS = [0.15, 0.15, 0.50, 0.20]
TICKET_CHANNELS = ["email", "chat", "phone"]
TICKET_CHANNEL_WEIGHTS = [0.50, 0.35, 0.15]
USER_ROLES = ["admin", "member", "viewer"]
USER_ROLE_WEIGHTS = [0.15, 0.50, 0.35]
USER_STATUSES = ["active", "invited", "disabled"]
USER_STATUS_WEIGHTS = [0.85, 0.06, 0.09]


@dataclass(frozen=True)
class GeneratorConfig:
    seed: int = 42
    num_orgs: int = 300
    num_users: int = 1500
    num_invoices: int = 5000
    num_tickets: int = 3000
    num_usage_events: int | None = None
    months: int = 18
    end_date: date = date(2026, 12, 15)
    usage_events_per_user_per_month: int = 20

    @property
    def effective_usage_events(self) -> int:
        if self.num_usage_events is not None:
            return int(self.num_usage_events)
        return int(self.num_users * self.months * self.usage_events_per_user_per_month)


def _ts_seconds(ts: Any) -> int:
    return int(pd.Timestamp(ts).value // 1_000_000_000)


def _from_seconds(secs: Any) -> pd.Timestamp | pd.DatetimeIndex:
    if np.isscalar(secs):
        return pd.Timestamp(int(secs), unit="s", tz="UTC")
    return pd.to_datetime(np.asarray(secs, dtype="int64"), unit="s", utc=True)


def _scalar_seconds(rng: np.random.Generator, lo: int, hi: int) -> int:
    if hi <= lo:
        return int(lo)
    return int(rng.integers(lo, hi + 1))


def _generate_organizations(rng: np.random.Generator, config: GeneratorConfig, window_start: pd.Timestamp, end_dt: pd.Timestamp) -> pd.DataFrame:
    n = config.num_orgs
    tiers = rng.choice(PLAN_TIERS, p=PLAN_TIER_WEIGHTS, size=n)
    seats = np.array(
        [
            int(rng.integers(PLAN_SEATS[tier][0], PLAN_SEATS[tier][1] + 1))
            for tier in tiers
        ],
        dtype="int64",
    )
    countries = rng.choice(COUNTRIES, size=n)
    prefixes = rng.choice(ORG_PREFIXES, size=n)
    suffixes = rng.choice(ORG_SUFFIXES, size=n)
    names = [f"{p} {s} {i + 1}" for i, (p, s) in enumerate(zip(prefixes, suffixes))]

    start_sec = _ts_seconds(window_start)
    end_sec = _ts_seconds(end_dt)
    created_hi = min(start_sec + 30 * 86400, max(start_sec, end_sec - 86400))
    created_secs = rng.integers(start_sec, created_hi + 1, size=n)
    updated_secs = np.array(
        [
            _scalar_seconds(rng, int(c), min(end_sec, int(c) + 540 * 86400))
            for c in created_secs
        ],
        dtype="int64",
    )
    return pd.DataFrame(
        {
            "id": np.arange(1, n + 1, dtype="int64"),
            "name": names,
            "country": countries,
            "plan_tier": tiers,
            "seats": seats,
            "created_at": _from_seconds(created_secs),
            "updated_at": _from_seconds(updated_secs),
        }
    )


def _generate_users(rng: np.random.Generator, config: GeneratorConfig, orgs: pd.DataFrame, end_dt: pd.Timestamp) -> pd.DataFrame:
    n_users = config.num_users
    n_orgs = len(orgs)
    if n_users <= 0 or n_orgs <= 0:
        return pd.DataFrame(
            columns=[
                "id", "organization_id", "email", "full_name", "role", "status",
                "created_at", "last_active_at",
            ]
        )

    org_ids = orgs["id"].to_numpy()
    org_tiers = orgs["plan_tier"].to_numpy()
    org_seats = orgs["seats"].to_numpy(dtype="float64")
    org_created_secs = np.array(
        [_ts_seconds(t) for t in orgs["created_at"]], dtype="int64"
    )

    allocated_orgs: list[int] = []
    n_owners = min(n_users, n_orgs)
    allocated_orgs.extend(range(n_owners))
    if n_users > n_owners:
        weights = org_seats / org_seats.sum()
        extra = rng.choice(n_orgs, size=n_users - n_owners, p=weights)
        allocated_orgs.extend(int(x) for x in extra)

    end_sec = _ts_seconds(end_dt)
    first_name_idx = rng.integers(0, len(FIRST_NAMES), size=n_users)
    last_name_idx = rng.integers(0, len(LAST_NAMES), size=n_users)
    roles = rng.choice(USER_ROLES, p=USER_ROLE_WEIGHTS, size=n_users)
    statuses = rng.choice(USER_STATUSES, p=USER_STATUS_WEIGHTS, size=n_users)

    rows: list[dict[str, Any]] = []
    seen_org_users: set[int] = set()
    for i in range(n_users):
        org_idx = allocated_orgs[i]
        org_id = int(org_ids[org_idx])
        tier = str(org_tiers[org_idx])
        created_sec = _scalar_seconds(rng, int(org_created_secs[org_idx]), max(int(org_created_secs[org_idx]), end_sec - 60))
        status = str(statuses[i])
        if status == "active":
            last_active_sec = _scalar_seconds(rng, created_sec, max(created_sec, end_sec))
        else:
            last_active_sec = _scalar_seconds(rng, created_sec, max(created_sec, min(end_sec, created_sec + 90 * 86400)))
        role = "owner" if org_id not in seen_org_users else str(roles[i])
        seen_org_users.add(org_id)
        email = f"user{i + 1}@example.com"
        full_name = f"{FIRST_NAMES[int(first_name_idx[i])]} {LAST_NAMES[int(last_name_idx[i])]}"
        rows.append(
            {
                "id": i + 1,
                "organization_id": org_id,
                "email": email,
                "full_name": full_name,
                "role": role,
                "status": status,
                "created_at": _from_seconds(created_sec),
                "last_active_at": _from_seconds(last_active_sec),
            }
        )
    df = pd.DataFrame(rows)
    return df


def _generate_subscriptions(rng: np.random.Generator, orgs: pd.DataFrame, end_dt: pd.Timestamp) -> pd.DataFrame:
    end_sec = _ts_seconds(end_dt)
    rows: list[dict[str, Any]] = []
    sub_id = 1
    for org in orgs.itertuples(index=False):
        org_id = int(org.id)
        org_created_sec = _ts_seconds(org.created_at)
        current_tier = str(org.plan_tier)
        base_seats = int(org.seats)
        max_subs = 2 if rng.random() < 0.15 else 1
        cursor_sec = org_created_sec

        for sub_idx in range(max_subs):
            start_sec = _scalar_seconds(rng, cursor_sec, max(cursor_sec, min(end_sec - 3600, cursor_sec + 14 * 86400)))
            if sub_idx == 1 and rng.random() < 0.35:
                current_tier = str(rng.choice(PLAN_TIERS))
            seats = max(1, int(round(base_seats * rng.uniform(0.8, 1.2))))
            mrr = round(PLAN_PRICE_PER_SEAT[current_tier] * seats, 2)

            roll = rng.random()
            if roll < 0.05:
                status = "trialing"
            elif roll < 0.17:
                status = "canceled"
            elif roll < 0.24:
                status = "past_due"
            else:
                status = "active"

            trial_end_sec: int | None = None
            ended_sec: int | None = None
            if status == "trialing":
                trial_end_sec = min(end_sec, start_sec + 14 * 86400)
            elif status == "canceled":
                remaining_days = (end_sec - start_sec) // 86400
                if remaining_days <= 31:
                    status = "active"
                else:
                    max_end_days = int(min(300, remaining_days - 1))
                    ended_sec = start_sec + int(rng.integers(30, max(31, max_end_days + 1))) * 86400
                    ended_sec = min(ended_sec, end_sec)

            rows.append(
                {
                    "id": sub_id,
                    "organization_id": org_id,
                    "plan_tier": current_tier,
                    "status": status,
                    "mrr": mrr,
                    "seats": seats,
                    "started_at": _from_seconds(start_sec),
                    "ended_at": _from_seconds(ended_sec) if ended_sec is not None else pd.NaT,
                    "trial_end_at": _from_seconds(trial_end_sec) if trial_end_sec is not None else pd.NaT,
                }
            )
            sub_id += 1
            if ended_sec is None:
                break
            cursor_sec = ended_sec + int(rng.integers(1, 21)) * 86400
            if cursor_sec + 30 * 86400 >= end_sec:
                break

    df = pd.DataFrame(rows)
    for col in ["ended_at", "trial_end_at"]:
        df[col] = pd.to_datetime(df[col], utc=True)
    return df


def _generate_invoices(rng: np.random.Generator, num_invoices: int, orgs: pd.DataFrame, subs: pd.DataFrame, end_dt: pd.Timestamp) -> pd.DataFrame:
    if num_invoices <= 0 or subs.empty:
        return pd.DataFrame(
            columns=[
                "id", "organization_id", "subscription_id", "number", "amount",
                "currency", "status", "issued_at", "due_at", "paid_at",
            ]
        )
    end_sec = _ts_seconds(end_dt)
    sub_rows = list(subs.itertuples(index=False))
    n_subs = len(sub_rows)
    rows: list[dict[str, Any]] = []
    for i in range(1, num_invoices + 1):
        sub = sub_rows[int(rng.integers(0, n_subs))]
        started_sec = _ts_seconds(sub.started_at)
        if pd.notna(sub.ended_at):
            latest = min(end_sec, _ts_seconds(sub.ended_at))
        else:
            latest = end_sec
        issued_sec = _scalar_seconds(rng, started_sec, max(started_sec, latest))
        due_sec = issued_sec + 30 * 86400
        amount = float(sub.mrr) if float(sub.mrr) > 0 else round(
            PLAN_PRICE_PER_SEAT[str(sub.plan_tier)] * int(sub.seats), 2
        )
        roll = rng.random()
        if roll < 0.80:
            status = "paid"
        elif roll < 0.90:
            status = "open"
        elif roll < 0.97:
            status = "overdue" if due_sec <= end_sec else "open"
        else:
            status = "void"

        paid_sec: int | None = None
        if status == "paid":
            paid_sec = min(end_sec, issued_sec + int(rng.integers(0, 26)) * 86400)
        currency = str(rng.choice(["USD", "EUR", "GBP"], p=[0.80, 0.12, 0.08]))
        rows.append(
            {
                "id": i,
                "organization_id": int(sub.organization_id),
                "subscription_id": int(sub.id),
                "number": f"INV-{i:06d}",
                "amount": round(amount, 2),
                "currency": currency,
                "status": status,
                "issued_at": _from_seconds(issued_sec),
                "due_at": _from_seconds(due_sec),
                "paid_at": _from_seconds(paid_sec) if paid_sec is not None else pd.NaT,
            }
        )
    df = pd.DataFrame(rows)
    df["paid_at"] = pd.to_datetime(df["paid_at"], utc=True)
    return df


def _generate_usage_events(rng: np.random.Generator, n_events: int, orgs: pd.DataFrame, users: pd.DataFrame, end_dt: pd.Timestamp) -> pd.DataFrame:
    if n_events <= 0 or users.empty:
        return pd.DataFrame(
            columns=[
                "id", "organization_id", "user_id", "feature", "event_type",
                "occurred_at", "payload",
            ]
        )
    end_sec = _ts_seconds(end_dt)
    tier_by_org = {int(r.id): str(r.plan_tier) for r in orgs.itertuples(index=False)}

    user_ids = users["id"].to_numpy(dtype="int64")
    user_org_ids = users["organization_id"].to_numpy(dtype="int64")
    user_status = users["status"].to_numpy()
    user_created_secs = np.array([_ts_seconds(t) for t in users["created_at"]], dtype="int64")
    user_tiers = np.array([tier_by_org[int(o)] for o in user_org_ids])
    status_factor = np.where(user_status == "active", 1.0, np.where(user_status == "disabled", 0.2, 0.1))
    tier_factor = np.array([PLAN_USAGE_FACTOR[t] for t in user_tiers])
    weights = status_factor * tier_factor
    weights = weights / weights.sum()

    user_idx = rng.choice(len(user_ids), size=n_events, p=weights)
    org_ids = user_org_ids[user_idx]
    chosen_tiers = user_tiers[user_idx]
    chosen_users = user_ids[user_idx]

    features = np.empty(n_events, dtype=object)
    for tier in PLAN_TIERS:
        mask = chosen_tiers == tier
        count = int(mask.sum())
        if count:
            features[mask] = rng.choice(FEATURES, size=count, p=FEATURE_MIX[tier])
    event_types = rng.choice(["view", "create", "update", "export"], p=[0.55, 0.20, 0.15, 0.10], size=n_events)
    durations = rng.integers(100, 60000, size=n_events)

    starts = user_created_secs[user_idx]
    spans = np.maximum(0, end_sec - starts)
    occurred_secs = starts + (rng.random(n_events) * spans).astype("int64")
    np.clip(occurred_secs, starts, end_sec, out=occurred_secs)

    payloads = [
        json.dumps({"source": "app", "duration_ms": int(durations[i])}, separators=(",", ":"))
        for i in range(n_events)
    ]
    return pd.DataFrame(
        {
            "id": np.arange(1, n_events + 1, dtype="int64"),
            "organization_id": org_ids.astype("int64"),
            "user_id": chosen_users.astype("int64"),
            "feature": features,
            "event_type": event_types,
            "occurred_at": _from_seconds(occurred_secs),
            "payload": payloads,
        }
    )


def _generate_support_tickets(rng: np.random.Generator, n_tickets: int, orgs: pd.DataFrame, users: pd.DataFrame, end_dt: pd.Timestamp) -> pd.DataFrame:
    if n_tickets <= 0 or orgs.empty:
        return pd.DataFrame(
            columns=[
                "id", "organization_id", "user_id", "subject", "priority", "status",
                "channel", "created_at", "first_response_at", "resolved_at",
                "satisfaction_score",
            ]
        )
    end_sec = _ts_seconds(end_dt)
    org_ids = orgs["id"].to_numpy(dtype="int64")
    org_created_secs = np.array([_ts_seconds(t) for t in orgs["created_at"]], dtype="int64")
    org_tier_factor = np.array([PLAN_USAGE_FACTOR[str(t)] for t in orgs["plan_tier"]])
    org_weights = org_tier_factor / org_tier_factor.sum()

    users_by_org: dict[int, list[tuple[int, int]]] = {}
    for u in users.itertuples(index=False):
        users_by_org.setdefault(int(u.organization_id), []).append(
            (int(u.id), _ts_seconds(u.created_at))
        )

    rows: list[dict[str, Any]] = []
    for i in range(1, n_tickets + 1):
        org_idx = int(rng.choice(len(org_ids), p=org_weights))
        org_id = int(org_ids[org_idx])
        candidates = users_by_org.get(org_id, [])
        user_id: int | None = None
        user_created = int(org_created_secs[org_idx])
        if candidates and rng.random() < 0.85:
            chosen = candidates[int(rng.integers(0, len(candidates)))]
            user_id, user_created = chosen
        created_sec = _scalar_seconds(
            rng,
            max(int(org_created_secs[org_idx]), user_created),
            max(max(int(org_created_secs[org_idx]), user_created), end_sec - 3600),
        )
        subject = str(rng.choice(TICKET_SUBJECTS))
        priority = str(rng.choice(TICKET_PRIORITIES, p=TICKET_PRIORITY_WEIGHTS))
        status = str(rng.choice(TICKET_STATUSES, p=TICKET_STATUS_WEIGHTS))
        channel = str(rng.choice(TICKET_CHANNELS, p=TICKET_CHANNEL_WEIGHTS))

        first_response_sec: int | None = None
        resolved_sec: int | None = None
        if not (status == "open" and rng.random() < 0.6):
            first_response_sec = min(end_sec, created_sec + int(rng.integers(5, 1441)) * 60)
        if status in ("resolved", "closed"):
            base = first_response_sec if first_response_sec is not None else created_sec
            resolved_sec = min(end_sec, base + int(rng.integers(30, 4321)) * 60)
            if resolved_sec < created_sec:
                resolved_sec = min(end_sec, created_sec)

        score: int | None = None
        if resolved_sec is not None and rng.random() < 0.75:
            score = int(rng.integers(1, 6))

        rows.append(
            {
                "id": i,
                "organization_id": org_id,
                "user_id": user_id,
                "subject": subject,
                "priority": priority,
                "status": status,
                "channel": channel,
                "created_at": _from_seconds(created_sec),
                "first_response_at": _from_seconds(first_response_sec) if first_response_sec is not None else pd.NaT,
                "resolved_at": _from_seconds(resolved_sec) if resolved_sec is not None else pd.NaT,
                "satisfaction_score": score,
            }
        )
    df = pd.DataFrame(rows)
    for col in ["first_response_at", "resolved_at"]:
        df[col] = pd.to_datetime(df[col], utc=True)
    df["user_id"] = pd.array(
        [None if v is None or pd.isna(v) else int(v) for v in df["user_id"]],
        dtype="Int64",
    )
    df["satisfaction_score"] = pd.array(
        [None if v is None or pd.isna(v) else int(v) for v in df["satisfaction_score"]],
        dtype="Int64",
    )
    return df


def generate_dataset(rng: np.random.Generator, config: GeneratorConfig | None = None) -> dict[str, pd.DataFrame]:
    """Generate the six deterministic source DataFrames."""
    if config is None:
        config = GeneratorConfig(seed=int(rng.integers(0, 2**31 - 1)))
    end_dt = pd.Timestamp(config.end_date).tz_localize("UTC")
    window_start = end_dt - pd.DateOffset(months=config.months)

    organizations = _generate_organizations(rng, config, window_start, end_dt)
    users = _generate_users(rng, config, organizations, end_dt)
    subscriptions = _generate_subscriptions(rng, organizations, end_dt)
    invoices = _generate_invoices(rng, config.num_invoices, organizations, subscriptions, end_dt)
    usage_events = _generate_usage_events(rng, config.effective_usage_events, organizations, users, end_dt)
    support_tickets = _generate_support_tickets(rng, config.num_tickets, organizations, users, end_dt)

    return {
        "organizations": organizations,
        "users": users,
        "subscriptions": subscriptions,
        "invoices": invoices,
        "usage_events": usage_events,
        "support_tickets": support_tickets,
    }


def config_from_settings(settings: Any) -> GeneratorConfig:
    """Build a GeneratorConfig from runtime settings / env overrides."""
    return GeneratorConfig(
        seed=settings.seed,
        num_orgs=settings.num_orgs,
    )
