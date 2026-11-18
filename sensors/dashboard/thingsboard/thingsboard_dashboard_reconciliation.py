"""Load and save checked-in ThingsBoard dashboards through direct owners.

Import and replacement commands retain title-selection, existence, identity, and result policy,
while their shared command owner handles common CLI and output behavior. This module owns the
reusable export read, optional live-definition fetch, pure payload preparation, authenticated
save, and returned-ID extraction lifecycle between those policies.
"""

from __future__ import annotations

from dataclasses import dataclass as _dataclass
from pathlib import Path as _Path
from typing import Any as _Any

from sensors.dashboard.thingsboard.thingsboard_dashboard_payloads import (
    dashboard_title as _dashboard_title,
)
from sensors.dashboard.thingsboard.thingsboard_dashboard_payloads import (
    prepare_dashboard_payload as _prepare_dashboard_payload,
)
from sensors.thingsboard.thingsboard_entities import (
    entity_id_from_item as _entity_id_from_item,
)
from sensors.dashboard.thingsboard.thingsboard_dashboards import (
    fetch_dashboard as _fetch_dashboard,
)
from sensors.dashboard.thingsboard.thingsboard_dashboards import (
    save_dashboard as _save_dashboard,
)
from sensors.thingsboard.thingsboard_transport import (
    ThingsBoardSession as _ThingsBoardSession,
)
from common.io.json_helpers import load_json_object as _load_json_object


@_dataclass(frozen=True)
class DashboardExport:
    """Pair a checked-in dashboard payload with its normalized identity.

    Attributes:
        source_path: JSON file from which the dashboard was loaded.
        title: Validated non-empty dashboard title used by command policy.
        payload: Object-shaped checked-in dashboard definition.
    """

    source_path: _Path
    title: str
    payload: dict[str, _Any]


def load_dashboard_export(dashboard_path: _Path) -> DashboardExport:
    """Load and validate one checked-in dashboard export.

    Args:
        dashboard_path: JSON dashboard export to read.

    Returns:
        Dashboard payload paired with its source path and normalized title.

    Raises:
        OSError: If the export cannot be read.
        ValueError: If the JSON is not an object or lacks a non-empty title.
    """

    payload = _load_json_object(dashboard_path)
    return DashboardExport(
        source_path=dashboard_path,
        title=_dashboard_title(payload),
        payload=payload,
    )


def save_dashboard_export(
    session: _ThingsBoardSession,
    export: DashboardExport,
    *,
    existing_dashboard_id: str | None,
    preserve_live_weather_station_layout: bool,
) -> str | None:
    """Prepare and save one dashboard export as a create or in-place update.

    Args:
        session: Authenticated ThingsBoard connection used for the optional read and save.
        export: Validated checked-in dashboard export to persist.
        existing_dashboard_id: Current dashboard ID for an update, or ``None`` for a create.
        preserve_live_weather_station_layout: Whether an updated Weather Station dashboard
            retains its live widget coordinates.

    Returns:
        Dashboard ID extracted from the saved response, or ``None`` when the response omits a
        usable ID. Direct commands retain their operation-specific missing-ID or mismatched-ID
        errors.

    Raises:
        OSError: If an authenticated dashboard request fails.
        ValueError: If the live dashboard, prepared payload, or saved response is malformed.
    """

    existing_dashboard = (
        _fetch_dashboard(session, dashboard_id=existing_dashboard_id)
        if existing_dashboard_id is not None
        else None
    )
    saved = _save_dashboard(
        session,
        payload=_prepare_dashboard_payload(
            export.payload,
            existing_dashboard=existing_dashboard,
            preserve_live_weather_station_layout=preserve_live_weather_station_layout,
        ),
    )
    return _entity_id_from_item(saved)


__all__ = ["DashboardExport", "load_dashboard_export", "save_dashboard_export"]
