"""Offline regression tests for Metabase dashboard-name validation."""

from setup_metabase import validate_dashboard_names

REQUIRED = {
    "SaaS KPI Overview",
    "Revenue & Billing",
    "Feature Adoption & Engagement",
    "Support & Customer Health",
}


def test_exact_names_pass() -> None:
    missing, extra = validate_dashboard_names(REQUIRED, REQUIRED)
    assert missing == []
    assert extra == []


def test_missing_required_detected() -> None:
    existing = set(REQUIRED) - {"SaaS KPI Overview"}
    missing, extra = validate_dashboard_names(existing, REQUIRED)
    assert missing == ["SaaS KPI Overview"]
    assert extra == []


def test_builtin_extra_detected() -> None:
    existing = set(REQUIRED) | {"E-commerce Insights"}
    missing, extra = validate_dashboard_names(existing, REQUIRED)
    assert missing == []
    assert extra == ["E-commerce Insights"]
