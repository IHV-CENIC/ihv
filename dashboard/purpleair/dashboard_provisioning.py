"""Provision and publish the repository-controlled PurpleAir ThingsBoard dashboard."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from dashboard.purpleair import thingsboard_device as _device_profile
from dashboard.purpleair.dashboard_chart_specs import DASHBOARD_TITLE
from dashboard.purpleair.dashboard_generation import build_public_dashboard
from dashboard.thingsboard import thingsboard_reference_device as _reference_device
from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession,
    session_request,
)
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
    """Keep the comparison datasource readable from the anonymous dashboard.

    Args:
        session: Authenticated ThingsBoard connection.

    Returns:
        ``True`` when this call creates the Public assignment, otherwise ``False``.

    Raises:
        ValueError: If ThingsBoard returns malformed device information.
    """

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
    """Return the Public customer ID from an assigned dashboard payload.

    Args:
        dashboard: ThingsBoard dashboard with optional customer assignments.

    Returns:
        Non-empty Public customer identifier.

    Raises:
        ValueError: If no valid Public assignment exists.
    """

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
    """Return the public dashboard and whether this call assigned it.

    Args:
        session: Authenticated ThingsBoard connection.
        dashboard_id: Dashboard requiring anonymous access.

    Returns:
        Public dashboard payload and whether this call created its assignment.

    Raises:
        ValueError: If an assignment response is malformed.
    """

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
    """Build the anonymous ThingsBoard route for one public dashboard.

    Args:
        session: ThingsBoard connection containing the public base URL.
        dashboard_id: Published dashboard identifier.
        public_customer_id: Public customer assignment identifier.

    Returns:
        Anonymous dashboard URL.
    """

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
    """Create or update the PurpleAir dashboard and publish its data sources.

    Args:
        session: Authenticated ThingsBoard connection.
        template_path: Checked-in dashboard template export.
        output_path: Destination for the current public dashboard export.
        reconciliation_path: Destination for the credential-free provisioning report.
        page_size: Dashboard-list page size used for exact-title lookup.

    Returns:
        Public dashboard, device, assignment, and output-path report.

    Raises:
        ValueError: If required devices, dashboard IDs, or Public assignments are absent.
    """

    device = _reference_device.find_device(
        session,
        device_name=_device_profile.DEVICE_PROFILE.name,
    )
    if device is None:
        raise ValueError("PurpleAir IHV device must be provisioned before its dashboard")
    current_device_id = _reference_device.device_id(device)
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

    device_public_assignment_created = _reference_device.ensure_device_public(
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
        "deviceName": _device_profile.DEVICE_PROFILE.name,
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
