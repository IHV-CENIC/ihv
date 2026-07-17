"""Read ThingsBoard dashboard summaries and definitions through the shared REST transport."""

from __future__ import annotations

import ssl as _ssl
from typing import Any as _Any
from urllib.parse import urlencode as _urlencode

from dashboard.thingsboard.thingsboard_api import api_request as _api_request
from dashboard.thingsboard.thingsboard_api import entity_id_from_value as _entity_id_from_value


def dashboard_id_from_item(item: dict[str, _Any]) -> str | None:
    """Extract a dashboard UUID from a summary or full dashboard payload."""

    return _entity_id_from_value(item.get("id"))


def fetch_dashboard(
    *,
    base_url: str,
    headers: dict[str, str],
    ssl_context: _ssl.SSLContext | None,
    dashboard_id: str,
) -> dict[str, _Any]:
    """Fetch one ThingsBoard dashboard definition by ID.

    Raises:
        ValueError: If the endpoint does not return an object-shaped dashboard payload.
    """

    payload = _api_request(
        base_url=base_url,
        path=f"/api/dashboard/{dashboard_id}",
        method="GET",
        headers=headers,
        ssl_context=ssl_context,
    )
    if not isinstance(payload, dict):
        raise ValueError(f"ThingsBoard dashboard {dashboard_id} did not return JSON")
    return payload


def fetch_dashboards(
    *,
    base_url: str,
    headers: dict[str, str],
    ssl_context: _ssl.SSLContext | None,
    page_size: int,
    page: int = 0,
) -> dict[str, _Any]:
    """Fetch one tenant dashboard summary page.

    Raises:
        ValueError: If the endpoint does not return an object-shaped page payload.
    """

    query = _urlencode({"pageSize": page_size, "page": page})
    payload = _api_request(
        base_url=base_url,
        path=f"/api/tenant/dashboards?{query}",
        method="GET",
        headers=headers,
        ssl_context=ssl_context,
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard dashboard list did not return a page payload")
    return payload


__all__ = ["dashboard_id_from_item", "fetch_dashboard", "fetch_dashboards"]
