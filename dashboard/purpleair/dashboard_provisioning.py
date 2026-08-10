"""Provision and publish the repository-controlled PurpleAir ThingsBoard dashboard."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from dashboard.purpleair import thingsboard_device
from dashboard.purpleair.dashboard_chart_specs import DASHBOARD_TITLE
from dashboard.purpleair.dashboard_generation import build_public_dashboard
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession, session_request
from dashboard.thingsboard.thingsboard_dashboard_payloads import prepare_dashboard_payload
from dashboard.thingsboard.thingsboard_dashboards import (
    dashboard_id_from_item,
    fetch_dashboard,
    find_dashboard_id_by_title,
    save_dashboard,
)
from scripts.json_helpers import load_json_object, write_json


ATMOS41_DEVICE_ID = "a4302a80-afca-11f0-b774-495d95d2e440"


def ensure_atmos41_public(session: ThingsBoardSession) -> bool:
    """Keep the comparison datasource readable from the anonymous dashboard."""

    info = session_request(
        session,
        path=f"/api/device/info/{ATMOS41_DEVICE_ID}",
        method="GET",
    )
    if not isinstance(info, dict):
        raise ValueError("ThingsBoard ATMOS 41 device-info response is not an object")
    if info.get("customerIsPublic") is True:
        return False
    session_request(
        session,
        path=f"/api/customer/public/device/{ATMOS41_DEVICE_ID}",
        method="POST",
    )
    return True


def _public_customer_id(dashboard: dict[str, Any]) -> str:
    """Return the Public customer ID from an assigned dashboard payload."""

    assigned_customers = dashboard.get("assignedCustomers")
    if not isinstance(assigned_customers, list):
        raise ValueError("Public PurpleAir dashboard has no assigned customer list")
    for assignment in assigned_customers:
        if not isinstance(assignment, dict) or assignment.get("public") is not True:
            continue
        customer_id = assignment.get("customerId")
        if isinstance(customer_id, dict):
            identifier = customer_id.get("id")
            if isinstance(identifier, str) and identifier:
                return identifier
    raise ValueError("PurpleAir dashboard is not assigned to the Public customer")


def ensure_dashboard_public(
    session: ThingsBoardSession,
    *,
    dashboard_id: str,
) -> tuple[dict[str, Any], bool]:
    """Return the public dashboard payload and whether this call created its assignment."""

    current = fetch_dashboard(session, dashboard_id=dashboard_id)
    try:
        _public_customer_id(current)
    except ValueError:
        assigned = session_request(
            session,
            path=f"/api/customer/public/dashboard/{dashboard_id}",
            method="POST",
        )
        if not isinstance(assigned, dict):
            raise ValueError("ThingsBoard public dashboard assignment did not return JSON")
        _public_customer_id(assigned)
        return assigned, True
    return current, False


def public_dashboard_url(
    session: ThingsBoardSession,
    *,
    dashboard_id: str,
    public_customer_id: str,
) -> str:
    """Build the anonymous ThingsBoard route for one public dashboard."""

    query = urlencode({"publicId": public_customer_id})
    return f"{session.base_url.rstrip('/')}/dashboard/{dashboard_id}?{query}"


def provision_public_dashboard(
    session: ThingsBoardSession,
    *,
    template_path: Path,
    output_path: Path,
    reconciliation_path: Path,
    page_size: int = 100,
) -> dict[str, Any]:
    """Create or update the PurpleAir dashboard and publish its device and dashboard."""

    device = thingsboard_device.find_device(session)
    if device is None:
        raise ValueError("PurpleAir IHV device must be provisioned before its dashboard")
    current_device_id = thingsboard_device.device_id(device)
    generated = build_public_dashboard(
        load_json_object(template_path),
        device_id=current_device_id,
        atmos41_device_id=ATMOS41_DEVICE_ID,
    )

    existing_id = find_dashboard_id_by_title(
        session,
        title=DASHBOARD_TITLE,
        page_size=page_size,
    )
    existing_dashboard = (
        fetch_dashboard(session, dashboard_id=existing_id) if existing_id else None
    )
    saved = save_dashboard(
        session,
        payload=prepare_dashboard_payload(
            generated,
            existing_dashboard=existing_dashboard,
        ),
    )
    dashboard_id = dashboard_id_from_item(saved)
    if dashboard_id is None:
        raise ValueError("ThingsBoard did not return the PurpleAir dashboard ID")

    device_public_assignment_created = thingsboard_device.ensure_public(
        session,
        current_device_id=current_device_id,
    )
    atmos41_public_assignment_created = ensure_atmos41_public(session)
    public_dashboard, dashboard_public_assignment_created = ensure_dashboard_public(
        session,
        dashboard_id=dashboard_id,
    )
    public_customer_id = _public_customer_id(public_dashboard)
    public_url = public_dashboard_url(
        session,
        dashboard_id=dashboard_id,
        public_customer_id=public_customer_id,
    )
    report = {
        "dashboardTitle": DASHBOARD_TITLE,
        "dashboardId": dashboard_id,
        "dashboardAction": "updated" if existing_id else "created",
        "dashboardPublic": True,
        "dashboardPublicAssignmentCreated": dashboard_public_assignment_created,
        "deviceId": current_device_id,
        "deviceName": thingsboard_device.DEVICE_NAME,
        "devicePublic": True,
        "devicePublicAssignmentCreated": device_public_assignment_created,
        "atmos41DeviceId": ATMOS41_DEVICE_ID,
        "atmos41DevicePublic": True,
        "atmos41PublicAssignmentCreated": atmos41_public_assignment_created,
        "publicCustomerId": public_customer_id,
        "publicUrl": public_url,
        "template": str(template_path),
        "dashboardExport": str(output_path),
    }
    write_json(output_path, public_dashboard, create_parents=True)
    write_json(reconciliation_path, report, create_parents=True)
    return report


__all__ = [
    "ATMOS41_DEVICE_ID",
    "ensure_atmos41_public",
    "ensure_dashboard_public",
    "provision_public_dashboard",
    "public_dashboard_url",
]
