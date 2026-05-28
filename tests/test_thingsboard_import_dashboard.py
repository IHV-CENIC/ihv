"""Tests for the ad hoc ThingsBoard dashboard import helpers."""

from __future__ import annotations

import runpy
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "tmp" / "thingsboard_import_dashboard.py")
)

find_dashboard_id_in_page = SCRIPT_GLOBALS["find_dashboard_id_in_page"]
prepare_dashboard_payload = SCRIPT_GLOBALS["prepare_dashboard_payload"]


def test_find_dashboard_id_in_page_matches_exact_title() -> None:
    """Return only the dashboard ID whose title matches exactly."""
    items = [
        {"title": "Device Health", "id": {"entityType": "DASHBOARD", "id": "dash-1"}},
        {
            "title": "Soil Sensors by Block",
            "id": {"entityType": "DASHBOARD", "id": "dash-2"},
        },
    ]

    assert find_dashboard_id_in_page(items, "Soil Sensors by Block") == "dash-2"
    assert find_dashboard_id_in_page(items, "Missing") is None


def test_prepare_dashboard_payload_strips_server_fields_for_create() -> None:
    """Drop server-managed fields when preparing a create payload."""
    payload = {
        "title": "Soil Sensors by Block",
        "name": "Soil Sensors by Block",
        "id": {"entityType": "DASHBOARD", "id": "old-id"},
        "createdTime": 123,
        "tenantId": {"entityType": "TENANT", "id": "tenant"},
        "customerId": None,
        "assignedCustomers": [{"id": "customer"}],
        "configuration": {"widgets": {}},
    }

    prepared = prepare_dashboard_payload(payload, existing_dashboard=None)

    assert prepared["title"] == "Soil Sensors by Block"
    assert prepared["name"] == "Soil Sensors by Block"
    assert prepared["configuration"] == {"widgets": {}}
    assert "id" not in prepared
    assert "createdTime" not in prepared
    assert "tenantId" not in prepared
    assert "customerId" not in prepared
    assert "assignedCustomers" not in prepared


def test_prepare_dashboard_payload_merges_repo_fields_onto_existing_dashboard() -> None:
    """Preserve server-owned fields while overwriting repo-managed dashboard content."""
    payload = {
        "title": "Soil Sensors by Block",
        "name": "Soil Sensors by Block",
        "mobileHide": False,
        "configuration": {"widgets": {"new": {}}},
    }
    existing = {
        "id": {"entityType": "DASHBOARD", "id": "existing-id"},
        "title": "Old title",
        "name": "Old title",
        "createdTime": 123,
        "tenantId": {"entityType": "TENANT", "id": "tenant-id"},
        "configuration": {"widgets": {"old": {}}},
        "assignedCustomers": [],
    }

    prepared = prepare_dashboard_payload(payload, existing_dashboard=existing)

    assert prepared["id"] == {"entityType": "DASHBOARD", "id": "existing-id"}
    assert prepared["createdTime"] == 123
    assert prepared["tenantId"] == {"entityType": "TENANT", "id": "tenant-id"}
    assert prepared["title"] == "Soil Sensors by Block"
    assert prepared["name"] == "Soil Sensors by Block"
    assert prepared["configuration"] == {"widgets": {"new": {}}}
