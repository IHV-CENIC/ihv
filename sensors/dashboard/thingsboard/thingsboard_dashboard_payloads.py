"""Prepare repository-controlled ThingsBoard dashboard create and update payloads.

This module owns pure payload policy independently from authenticated dashboard reads and
writes. ``sensors.dashboard.thingsboard.thingsboard_dashboard_reconciliation`` composes it
with the direct endpoint owner for import and replacement commands.
"""

from __future__ import annotations

import copy
from typing import Any

from common.io.json_helpers import required_json_text as _required_json_text


_SYSTEM_ASSIGNED_FIELDS = {
    "assignedCustomers",
    "createdTime",
    "customerId",
    "publicCustomerId",
    "tenantId",
}

REPO_CONTROLLED_FIELDS = {
    "configuration",
    "image",
    "mobileHide",
    "mobileOrder",
    "name",
    "resources",
    "title",
}

_WEATHER_STATION_TITLE = "Weather Station"
_LAYOUT_FIELDS = ("sizeX", "sizeY", "mobileHeight", "row", "col")


def dashboard_title(payload: dict[str, Any]) -> str:
    """Return the normalized title used to match a dashboard create or update.

    Args:
        payload: Tracked or live ThingsBoard dashboard payload.

    Returns:
        Non-empty dashboard title without surrounding whitespace.

    Raises:
        ValueError: If the payload has no non-empty string title.
    """
    return _required_json_text(
        payload.get("title"),
        "title",
        error_message="Dashboard payload is missing a non-empty title",
    )


def _preserve_weather_station_layout(
    payload: dict[str, Any],
    existing_dashboard: dict[str, Any],
) -> None:
    """Copy live Weather Station widget coordinates into an update payload."""
    configuration = payload.get("configuration")
    live_configuration = existing_dashboard.get("configuration")
    if not isinstance(configuration, dict) or not isinstance(live_configuration, dict):
        return
    try:
        layouts = configuration["states"]["default"]["layouts"]["main"]["widgets"]
        live_layouts = live_configuration["states"]["default"]["layouts"]["main"]["widgets"]
    except KeyError:
        return
    widgets = configuration.get("widgets")
    if (
        not isinstance(layouts, dict)
        or not isinstance(live_layouts, dict)
        or not isinstance(widgets, dict)
    ):
        return
    for widget_id, widget in widgets.items():
        live_layout = live_layouts.get(widget_id)
        if not isinstance(live_layout, dict):
            continue
        layouts[widget_id] = copy.deepcopy(live_layout)
        for field in _LAYOUT_FIELDS:
            if field in live_layout:
                widget[field] = copy.deepcopy(live_layout[field])


def prepare_dashboard_payload(
    dashboard: dict[str, Any],
    *,
    existing_dashboard: dict[str, Any] | None,
    preserve_live_weather_station_layout: bool = True,
) -> dict[str, Any]:
    """Prepare one repository dashboard for creation or in-place update.

    Create payloads omit ThingsBoard-assigned identity fields. Update payloads retain live
    server fields while replacing only repository-controlled fields. Routine Weather Station
    updates also retain the live widget layout unless the caller explicitly disables that
    policy.

    Args:
        dashboard: Checked-in dashboard export supplying repository-controlled content.
        existing_dashboard: Current live dashboard payload for an update, or ``None`` for a
            create.
        preserve_live_weather_station_layout: Whether a Weather Station update retains live
            widget positions and dimensions.

    Returns:
        Independent payload ready for the ThingsBoard dashboard save endpoint.

    Raises:
        ValueError: If a required dashboard title is absent or empty.
    """
    if existing_dashboard is not None:
        payload = copy.deepcopy(existing_dashboard)
        for field in REPO_CONTROLLED_FIELDS:
            if field in dashboard:
                payload[field] = copy.deepcopy(dashboard[field])
        if (
            preserve_live_weather_station_layout
            and dashboard_title(dashboard) == _WEATHER_STATION_TITLE
        ):
            _preserve_weather_station_layout(payload, existing_dashboard)
        if "name" not in payload:
            payload["name"] = dashboard_title(dashboard)
        return payload

    payload = copy.deepcopy(dashboard)
    for field in _SYSTEM_ASSIGNED_FIELDS:
        payload.pop(field, None)
    payload.pop("id", None)
    if "name" not in payload:
        payload["name"] = dashboard_title(payload)
    return payload


__all__ = [
    "REPO_CONTROLLED_FIELDS",
    "dashboard_title",
    "prepare_dashboard_payload",
]
