"""Read paginated ThingsBoard dashboard summaries and definitions through sessions."""

from __future__ import annotations

from typing import Any as _Any
from urllib.parse import urlencode as _urlencode

from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession as _ThingsBoardSession,
)
from dashboard.thingsboard.thingsboard_entities import (
    entity_id_from_value as _entity_id_from_value,
)
from dashboard.thingsboard.thingsboard_transport import session_request as _session_request


def dashboard_id_from_item(item: dict[str, _Any]) -> str | None:
    """Extract a dashboard UUID from a summary or full dashboard payload."""

    return _entity_id_from_value(item.get("id"))


def fetch_dashboard(
    session: _ThingsBoardSession,
    *,
    dashboard_id: str,
) -> dict[str, _Any]:
    """Fetch one ThingsBoard dashboard definition by ID.

    Args:
        session: Authenticated ThingsBoard connection for the request.
        dashboard_id: ThingsBoard dashboard identifier.

    Returns:
        Object-shaped dashboard definition returned by ThingsBoard.

    Raises:
        ValueError: If the endpoint does not return an object-shaped dashboard payload.
    """

    payload = _session_request(
        session,
        path=f"/api/dashboard/{dashboard_id}",
        method="GET",
    )
    if not isinstance(payload, dict):
        raise ValueError(f"ThingsBoard dashboard {dashboard_id} did not return JSON")
    return payload


def fetch_dashboards(
    session: _ThingsBoardSession,
    *,
    page_size: int,
    page: int = 0,
) -> dict[str, _Any]:
    """Fetch one tenant dashboard summary page.

    Args:
        session: Authenticated ThingsBoard connection for the request.
        page_size: Number of dashboard summaries to request.
        page: Zero-based tenant dashboard page number.

    Returns:
        Object-shaped ThingsBoard dashboard page.

    Raises:
        ValueError: If the endpoint does not return an object-shaped page payload.
    """

    query = _urlencode({"pageSize": page_size, "page": page})
    payload = _session_request(
        session,
        path=f"/api/tenant/dashboards?{query}",
        method="GET",
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard dashboard list did not return a page payload")
    return payload


def fetch_all_dashboards(
    session: _ThingsBoardSession,
    *,
    page_size: int,
) -> list[dict[str, _Any]]:
    """Fetch every object-shaped dashboard summary from the authenticated tenant.

    Args:
        session: Authenticated ThingsBoard connection for every page request.
        page_size: Number of dashboard summaries to request per page.

    Returns:
        Dashboard summary objects from every returned tenant page, in API order.

    Raises:
        ValueError: If a dashboard page does not provide a list-shaped ``data`` field.
    """
    dashboards: list[dict[str, _Any]] = []
    page = 0
    while True:
        payload = fetch_dashboards(session, page_size=page_size, page=page)
        data = payload.get("data")
        if not isinstance(data, list):
            raise ValueError("ThingsBoard dashboard page is missing data")
        dashboards.extend(item for item in data if isinstance(item, dict))
        if payload.get("hasNext") is False or len(data) < page_size:
            return dashboards
        page += 1


def find_dashboard_id_by_title(
    session: _ThingsBoardSession,
    *,
    title: str,
    page_size: int,
) -> str | None:
    """Find an existing dashboard UUID by exact title across the tenant.

    Args:
        session: Authenticated ThingsBoard connection for every dashboard read.
        title: Exact dashboard title to find.
        page_size: Number of dashboard summaries to request per page.

    Returns:
        Matching dashboard ID, or ``None`` when the tenant has no exact title match.

    Raises:
        ValueError: If a dashboard page does not provide a list-shaped ``data`` field.
    """
    for item in fetch_all_dashboards(session, page_size=page_size):
        item_title = item.get("title")
        if isinstance(item_title, str) and item_title == title:
            return dashboard_id_from_item(item)
    return None


def save_dashboard(
    session: _ThingsBoardSession,
    *,
    payload: dict[str, _Any],
) -> dict[str, _Any]:
    """Create or update a dashboard through the ThingsBoard dashboard endpoint.

    Args:
        session: Authenticated ThingsBoard connection for the write request.
        payload: Create or update payload accepted by the dashboard API.

    Returns:
        Object-shaped saved dashboard payload.

    Raises:
        ValueError: If ThingsBoard does not return an object-shaped saved dashboard.
    """
    saved = _session_request(
        session,
        path="/api/dashboard",
        method="POST",
        payload=payload,
    )
    if not isinstance(saved, dict):
        raise ValueError("ThingsBoard dashboard save did not return JSON")
    return saved


__all__ = [
    "dashboard_id_from_item",
    "fetch_dashboard",
    "fetch_dashboards",
    "fetch_all_dashboards",
    "find_dashboard_id_by_title",
    "save_dashboard",
]
