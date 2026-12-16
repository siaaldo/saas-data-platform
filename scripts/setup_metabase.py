"""Provision Metabase against the local warehouse-db via the REST API.

Idempotent: skips existing database, cards, dashboards, and dashboard cards by
name/id. Exits non-zero if Metabase is unreachable or dashboards are missing.

Usage:
    python scripts/setup_metabase.py
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Any

import requests

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.settings import Settings, get_settings  # noqa: E402

DATABASE_NAME = "warehouse-db"

DASHBOARD_SPECS: list[dict[str, Any]] = [
    {
        "name": "SaaS KPI Overview",
        "description": "Headline SaaS metrics: MRR, active users, churn, net MRR growth.",
        "cards": [
            {
                "name": "Current MRR",
                "display": "scalar",
                "sql": (
                    "SELECT COALESCE(SUM(mrr), 0) AS mrr "
                    "FROM fact_mrr_daily "
                    "WHERE date = (SELECT MAX(date) FROM fact_mrr_daily)"
                ),
            },
            {
                "name": "Active Users (DAU / WAU / MAU)",
                "display": "table",
                "sql": (
                    "SELECT "
                    "(SELECT COALESCE(SUM(distinct_users), 0) FROM fact_usage_daily "
                    " WHERE date = (SELECT MAX(date) FROM fact_usage_daily)) AS dau, "
                    "(SELECT COALESCE(SUM(distinct_users), 0) FROM fact_usage_daily "
                    " WHERE date >= (SELECT MAX(date) - 7 FROM fact_usage_daily)) AS wau, "
                    "(SELECT COALESCE(SUM(distinct_users), 0) FROM fact_usage_daily "
                    " WHERE date >= (SELECT MAX(date) - 30 FROM fact_usage_daily)) AS mau"
                ),
            },
            {
                "name": "Churn Rate (latest day)",
                "display": "scalar",
                "sql": (
                    "SELECT CASE WHEN COUNT(*) = 0 THEN 0 ELSE "
                    "ROUND(SUM(CASE WHEN is_churned THEN 1 ELSE 0 END)::numeric "
                    "/ COUNT(*)::numeric, 4) END AS churn_rate "
                    "FROM fact_mrr_daily "
                    "WHERE date = (SELECT MAX(date) FROM fact_mrr_daily)"
                ),
            },
            {
                "name": "Net MRR Growth (30d)",
                "display": "scalar",
                "sql": (
                    "WITH latest AS (SELECT MAX(date) AS d FROM fact_mrr_daily) "
                    "SELECT "
                    "COALESCE(SUM(CASE WHEN f.date = l.d THEN f.mrr ELSE 0 END), 0) - "
                    "COALESCE(SUM(CASE WHEN f.date = l.d - 30 THEN f.mrr ELSE 0 END), 0) "
                    "AS net_mrr_growth_30d "
                    "FROM fact_mrr_daily f CROSS JOIN latest l "
                    "WHERE f.date IN (l.d, l.d - 30)"
                ),
            },
        ],
    },
    {
        "name": "Revenue & Billing",
        "description": "MRR trend, invoiced vs collected, plan-tier mix, overdue invoices.",
        "cards": [
            {
                "name": "MRR Trend",
                "display": "line",
                "sql": (
                    "SELECT date, SUM(mrr) AS mrr "
                    "FROM fact_mrr_daily GROUP BY date ORDER BY date"
                ),
            },
            {
                "name": "Invoiced vs Collected vs Overdue",
                "display": "table",
                "sql": (
                    "SELECT COALESCE(SUM(amount), 0) AS invoiced, "
                    "COALESCE(SUM(CASE WHEN is_paid THEN amount ELSE 0 END), 0) AS collected, "
                    "COALESCE(SUM(CASE WHEN status = 'overdue' THEN amount ELSE 0 END), 0) AS overdue "
                    "FROM fact_invoices"
                ),
            },
            {
                "name": "Plan Tier Mix",
                "display": "bar",
                "sql": (
                    "SELECT plan_tier, SUM(mrr) AS mrr FROM fact_mrr_daily "
                    "WHERE date = (SELECT MAX(date) FROM fact_mrr_daily) "
                    "GROUP BY plan_tier ORDER BY mrr DESC"
                ),
            },
            {
                "name": "Overdue Invoices",
                "display": "table",
                "sql": (
                    "SELECT invoice_id, organization_id, number, amount, currency, issued_at, due_at "
                    "FROM fact_invoices WHERE status = 'overdue' ORDER BY due_at LIMIT 100"
                ),
            },
        ],
    },
    {
        "name": "Feature Adoption & Engagement",
        "description": "Usage by feature, top features, DAU/MAU ratio, adoption by plan tier.",
        "cards": [
            {
                "name": "Usage Events by Feature Over Time",
                "display": "line",
                "sql": (
                    "SELECT date, feature, SUM(event_count) AS event_count "
                    "FROM fact_usage_daily GROUP BY date, feature ORDER BY date"
                ),
            },
            {
                "name": "Top Features",
                "display": "bar",
                "sql": (
                    "SELECT feature, SUM(event_count) AS event_count "
                    "FROM fact_usage_daily GROUP BY feature ORDER BY event_count DESC"
                ),
            },
            {
                "name": "DAU / MAU Ratio",
                "display": "scalar",
                "sql": (
                    "WITH latest AS (SELECT MAX(date) AS d FROM fact_usage_daily) "
                    "SELECT CASE WHEN mau = 0 THEN 0 "
                    "ELSE ROUND(dau::numeric / mau::numeric, 4) END AS dau_mau_ratio "
                    "FROM (SELECT "
                    "SUM(CASE WHEN date = (SELECT d FROM latest) THEN distinct_users ELSE 0 END) AS dau, "
                    "SUM(CASE WHEN date >= (SELECT d FROM latest) - 30 THEN distinct_users ELSE 0 END) AS mau "
                    "FROM fact_usage_daily) s"
                ),
            },
            {
                "name": "Feature Adoption by Plan Tier",
                "display": "table",
                "sql": (
                    "SELECT o.plan_tier, u.feature, SUM(u.event_count) AS event_count "
                    "FROM fact_usage_daily u "
                    "JOIN dim_organization o ON o.organization_id = u.organization_id "
                    "GROUP BY o.plan_tier, u.feature "
                    "ORDER BY o.plan_tier, event_count DESC"
                ),
            },
        ],
    },
    {
        "name": "Support & Customer Health",
        "description": "Ticket volume, response/resolution times, CSAT, at-risk accounts.",
        "cards": [
            {
                "name": "Ticket Volume by Priority and Status",
                "display": "bar",
                "sql": (
                    "SELECT priority, status, COUNT(*) AS tickets "
                    "FROM fact_support GROUP BY priority, status ORDER BY priority"
                ),
            },
            {
                "name": "Avg First Response & Resolution (minutes)",
                "display": "table",
                "sql": (
                    "SELECT ROUND(AVG(first_response_minutes), 1) AS avg_first_response_minutes, "
                    "ROUND(AVG(resolution_minutes), 1) AS avg_resolution_minutes "
                    "FROM fact_support"
                ),
            },
            {
                "name": "CSAT Score",
                "display": "scalar",
                "sql": (
                    "SELECT ROUND(AVG(satisfaction_score), 2) AS avg_csat "
                    "FROM fact_support WHERE satisfaction_score IS NOT NULL"
                ),
            },
            {
                "name": "At-Risk Accounts",
                "display": "table",
                "sql": (
                    "WITH recent_usage AS ("
                    " SELECT organization_id, SUM(event_count) AS events_30d "
                    " FROM fact_usage_daily "
                    " WHERE date >= (SELECT MAX(date) FROM fact_usage_daily) - 30 "
                    " GROUP BY organization_id"
                    "), open_high AS ("
                    " SELECT organization_id, COUNT(*) AS open_high_priority_tickets "
                    " FROM fact_support "
                    " WHERE status IN ('open', 'pending') AND priority IN ('high', 'urgent') "
                    " GROUP BY organization_id"
                    ") "
                    "SELECT o.organization_id, o.name, o.plan_tier, "
                    "COALESCE(r.events_30d, 0) AS events_30d, "
                    "h.open_high_priority_tickets "
                    "FROM dim_organization o "
                    "JOIN open_high h ON h.organization_id = o.organization_id "
                    "LEFT JOIN recent_usage r ON r.organization_id = o.organization_id "
                    "ORDER BY COALESCE(r.events_30d, 0) ASC, h.open_high_priority_tickets DESC "
                    "LIMIT 50"
                ),
            },
        ],
    },
]

# Metabase ships built-in sample content on first start. We hide only these
# known built-in sample dashboards (never arbitrary user dashboards) so the
# non-archived dashboard listing contains exactly what this script provisions.
BUILTIN_SAMPLE_DASHBOARDS: tuple[str, ...] = ("E-commerce Insights",)


def _as_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("data", "items", "results"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
    return []


def validate_dashboard_names(
    existing_names: set[str], required_names: set[str]
) -> tuple[list[str], list[str]]:
    """Return (missing, extra) relative to the required dashboard names."""
    missing = sorted(n for n in required_names if n not in existing_names)
    extra = sorted(n for n in existing_names if n not in required_names)
    return missing, extra


class MetabaseClient:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session_id: str | None = None

    def request(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        headers = dict(kwargs.pop("headers", {}) or {})
        if self.session_id:
            headers["X-Metabase-Session"] = self.session_id
        resp = self.session.request(
            method, f"{self.base_url}{path}", headers=headers, timeout=60, **kwargs
        )
        return resp

    def _raise_for_status(self, resp: requests.Response) -> None:
        try:
            resp.raise_for_status()
        except requests.HTTPError as exc:
            raise RuntimeError(
                f"{resp.request.method} {resp.request.url} -> HTTP {resp.status_code}: "
                f"{resp.text[:1000]}"
            ) from exc

    def wait_for_health(self, timeout_seconds: int = 300) -> None:
        deadline = time.monotonic() + timeout_seconds
        last_error: str = "no response yet"
        while time.monotonic() < deadline:
            try:
                resp = requests.get(f"{self.base_url}/api/health", timeout=5)
                if resp.status_code == 200:
                    return
                last_error = f"HTTP {resp.status_code}"
            except requests.RequestException as exc:
                last_error = str(exc)
            time.sleep(5)
        raise TimeoutError(
            f"Metabase not healthy at {self.base_url}/api/health after "
            f"{timeout_seconds}s ({last_error})"
        )

    def ensure_admin_and_login(self, email: str, password: str) -> None:
        props_resp = self.request("GET", "/api/session/properties")
        props_resp.raise_for_status()
        props = props_resp.json()
        setup_token = props.get("setup-token")
        if setup_token:
            setup_resp = self.session.post(
                f"{self.base_url}/api/setup",
                json={
                    "token": setup_token,
                    "user": {
                        "first_name": "Admin",
                        "last_name": "User",
                        "email": email,
                        "password": password,
                    },
                    "prefs": {
                        "site_name": "SaaS Analytics",
                        "allow_tracking": False,
                    },
                },
                timeout=60,
            )
            setup_resp.raise_for_status()
        login_resp = self.session.post(
            f"{self.base_url}/api/session",
            json={"username": email, "password": password},
            timeout=60,
        )
        login_resp.raise_for_status()
        payload = login_resp.json()
        if isinstance(payload, dict):
            session_id = payload.get("id")
        else:
            session_id = payload
        if not session_id:
            raise RuntimeError(f"Metabase login returned no session id: {payload!r}")
        self.session_id = str(session_id)

    def ensure_database(self, settings: Settings) -> int:
        resp = self.request("GET", "/api/database")
        resp.raise_for_status()
        for db in _as_list(resp.json()):
            if db.get("name") == DATABASE_NAME:
                return int(db["id"])

        details: dict[str, Any] = {
            "host": settings.warehouse_host,
            "port": int(settings.warehouse_port),
            "dbname": settings.warehouse_db,
            "user": settings.warehouse_user,
            "password": settings.warehouse_password,
            "ssl": False,
            "additional-options": "",
        }
        create_resp = self.request(
            "POST",
            "/api/database",
            json={
                "name": DATABASE_NAME,
                "engine": "postgres",
                "details": details,
                "is_full_sync": True,
                "is_on_demand": False,
            },
        )
        create_resp.raise_for_status()
        db_payload = create_resp.json()
        if "id" not in db_payload:
            raise RuntimeError(f"Database creation failed: {db_payload!r}")
        return int(db_payload["id"])

    def ensure_card(self, name: str, sql: str, display: str, database_id: int) -> int:
        resp = self.request("GET", "/api/card")
        resp.raise_for_status()
        for card in _as_list(resp.json()):
            if card.get("name") == name:
                return int(card["id"])

        create_resp = self.request(
            "POST",
            "/api/card",
            json={
                "name": name,
                "display": display,
                "dataset_query": {
                    "type": "native",
                    "native": {"query": sql, "template-tags": {}},
                    "database": database_id,
                },
                "visualization_settings": {},
                "description": None,
                "collection_id": None,
            },
        )
        create_resp.raise_for_status()
        card_payload = create_resp.json()
        if "id" not in card_payload:
            raise RuntimeError(f"Card creation failed for {name!r}: {card_payload!r}")
        return int(card_payload["id"])

    def ensure_dashboard(self, name: str, description: str) -> int:
        resp = self.request("GET", "/api/dashboard")
        resp.raise_for_status()
        for dash in _as_list(resp.json()):
            if dash.get("name") == name:
                return int(dash["id"])

        create_resp = self.request(
            "POST",
            "/api/dashboard",
            json={"name": name, "description": description},
        )
        create_resp.raise_for_status()
        payload = create_resp.json()
        if "id" not in payload:
            raise RuntimeError(f"Dashboard creation failed for {name!r}: {payload!r}")
        return int(payload["id"])

    def dashboard_card_ids(self, dashboard_id: int) -> set[int]:
        resp = self.request("GET", f"/api/dashboard/{dashboard_id}")
        resp.raise_for_status()
        payload = resp.json()
        ids: set[int] = set()
        for dc in payload.get("dashcards", []) or []:
            if "card_id" in dc:
                ids.add(int(dc["card_id"]))
            elif isinstance(dc.get("card"), dict) and "id" in dc["card"]:
                ids.add(int(dc["card"]["id"]))
        return ids

    def add_card_to_dashboard(
        self, dashboard_id: int, card_id: int, row: int, col: int
    ) -> None:
        resp = self.request("GET", f"/api/dashboard/{dashboard_id}")
        self._raise_for_status(resp)
        payload = resp.json()
        dashcards = list(payload.get("dashcards", []) or [])
        existing_ids: set[int] = set()
        for dc in dashcards:
            if "card_id" in dc and dc["card_id"] is not None:
                existing_ids.add(int(dc["card_id"]))
            elif isinstance(dc.get("card"), dict) and "id" in dc["card"]:
                existing_ids.add(int(dc["card"]["id"]))
        if card_id in existing_ids:
            return
        dashcards.append(
            {
                "id": -1,  # Metabase v0.66 PUT requires an id; -1 = create-new (one card per PUT, so -1 is unique here)
                "card_id": card_id,
                "row": row,
                "col": col,
                "size_x": 12,
                "size_y": 4,
            }
        )
        update_resp = self.request(
            "PUT",
            f"/api/dashboard/{dashboard_id}",
            json={
                "dashcards": dashcards,
                "tabs": payload.get("tabs") or [],
                "parameters": payload.get("parameters") or [],
            },
        )
        self._raise_for_status(update_resp)

    def list_dashboard_names(self) -> set[str]:
        resp = self.request("GET", "/api/dashboard")
        resp.raise_for_status()
        return {str(d.get("name")) for d in _as_list(resp.json())}

    def archive_builtin_sample_dashboards(self) -> None:
        """Archive Metabase's built-in sample dashboards (soft delete), idempotently.

        ``GET /api/dashboard`` excludes archived dashboards by default, so any
        allowlisted name found here is non-archived and must be archived. Only the
        exact names in ``BUILTIN_SAMPLE_DASHBOARDS`` are ever touched.
        """
        resp = self.request("GET", "/api/dashboard")
        self._raise_for_status(resp)
        for dash in _as_list(resp.json()):
            if dash.get("name") in BUILTIN_SAMPLE_DASHBOARDS:
                dash_id = int(dash["id"])
                archive_resp = self.request(
                    "PUT", f"/api/dashboard/{dash_id}", json={"archived": True}
                )
                self._raise_for_status(archive_resp)


def setup_metabase(settings: Settings, wait_seconds: int = 300) -> dict[str, Any]:
    client = MetabaseClient(settings.metabase_url)
    client.wait_for_health(timeout_seconds=wait_seconds)
    client.ensure_admin_and_login(
        settings.metabase_admin_email, settings.metabase_admin_password
    )
    client.archive_builtin_sample_dashboards()
    database_id = client.ensure_database(settings)

    dashboard_ids: dict[str, int] = {}
    for spec in DASHBOARD_SPECS:
        dashboard_id = client.ensure_dashboard(spec["name"], spec["description"])
        dashboard_ids[spec["name"]] = dashboard_id
        for i, card in enumerate(spec["cards"]):
            card_id = client.ensure_card(
                card["name"], card["sql"], card["display"], database_id
            )
            row = (i // 2) * 4
            col = (i % 2) * 12
            client.add_card_to_dashboard(dashboard_id, card_id, row, col)

    for spec in DASHBOARD_SPECS:
        name = spec["name"]
        dashboard_id = dashboard_ids[name]
        card_count = len(client.dashboard_card_ids(dashboard_id))
        if card_count != 4:
            raise RuntimeError(
                f"Dashboard {name!r} has {card_count} cards, expected 4"
            )

    existing_names = client.list_dashboard_names()
    required_names = {spec["name"] for spec in DASHBOARD_SPECS}
    missing, extra = validate_dashboard_names(existing_names, required_names)
    if missing:
        raise RuntimeError(f"Metabase dashboards missing after setup: {missing}")
    if extra:
        raise RuntimeError(
            f"Unexpected dashboards present after setup: {extra} "
            "(built-in samples must be archived by setup)"
        )

    return {
        "database_id": database_id,
        "dashboards": dashboard_ids,
    }


def main() -> int:
    settings = get_settings()
    wait_seconds = int(os.getenv("METABASE_WAIT_SECONDS", "300"))
    result = setup_metabase(settings, wait_seconds=wait_seconds)
    print(
        "Metabase setup complete: "
        f"database_id={result['database_id']}, "
        f"dashboards={len(result['dashboards'])}"
    )
    for name, dash_id in result["dashboards"].items():
        print(f"  - {name} (id={dash_id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
