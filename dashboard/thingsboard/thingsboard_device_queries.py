"""Read ThingsBoard device resources through one authenticated session.

This module owns device-info pagination, telemetry-key and attribute endpoint reads, and the
authenticated device snapshot shared by higher-level GIS and inventory projections. It does
not normalize device attributes or assemble command-specific reports.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from dashboard.thingsboard.thingsboard_auth import (
    load_authenticated_session as _load_authenticated_session,
)
from dashboard.thingsboard.thingsboard_entities import (
    entity_id_from_value as _entity_id_from_value,
)
from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession,
    session_request as _session_request,
)


@dataclass(frozen=True)
class DeviceSnapshot:
    """Hold an authenticated session and its tenant device-info snapshot.

    Attributes:
        session: Authenticated ThingsBoard connection used for device requests.
        device_infos: Tenant device-info payloads in ThingsBoard page order.
    """

    session: ThingsBoardSession
    device_infos: list[dict[str, Any]]


def fetch_device_infos(
    session: ThingsBoardSession,
    *,
    page_size: int,
) -> list[dict[str, Any]]:
    """Fetch every device-info page for the authenticated tenant.

    Args:
        session: Authenticated ThingsBoard connection for every page request.
        page_size: Number of device records requested per page.

    Returns:
        Device-info payloads in ThingsBoard page order.

    Raises:
        ValueError: If ThingsBoard returns a malformed device-info page.
    """

    page = 0
    devices: list[dict[str, Any]] = []
    while True:
        query = urlencode({"pageSize": page_size, "page": page})
        payload = _session_request(
            session,
            path=f"/api/tenant/deviceInfos?{query}",
            method="GET",
        )
        if not isinstance(payload, dict):
            raise ValueError("ThingsBoard device info list did not return a page payload")
        page_data = payload.get("data")
        if not isinstance(page_data, list):
            raise ValueError("ThingsBoard device info list payload is missing data")
        devices.extend(page_data)
        if not payload.get("hasNext"):
            return devices
        page += 1


def fetch_timeseries_keys(
    session: ThingsBoardSession,
    *,
    device_id: str,
) -> list[str]:
    """Fetch the sorted telemetry keys exposed by one device.

    Args:
        session: Authenticated ThingsBoard connection for the request.
        device_id: ThingsBoard device identifier.

    Returns:
        Distinct string telemetry keys in sorted order.

    Raises:
        ValueError: If ThingsBoard does not return a list of telemetry keys.
    """

    payload = _session_request(
        session,
        path=f"/api/plugins/telemetry/DEVICE/{device_id}/keys/timeseries",
        method="GET",
    )
    if not isinstance(payload, list):
        raise ValueError(
            f"ThingsBoard timeseries key list for device {device_id} did not return a list"
        )
    return sorted(key for key in payload if isinstance(key, str))


def fetch_latest_timeseries_values(
    session: ThingsBoardSession,
    *,
    device_id: str,
    keys: Sequence[str],
) -> dict[str, Any]:
    """Fetch the latest non-null value for each requested telemetry key.

    Args:
        session: Authenticated ThingsBoard session for the request.
        device_id: ThingsBoard device identifier.
        keys: Telemetry keys whose latest values should be read.

    Returns:
        Latest non-null values keyed by telemetry name. Missing keys and the null placeholder
        rows returned by ThingsBoard for unknown keys are omitted.

    Raises:
        ValueError: If ThingsBoard does not return an object-shaped payload.
    """

    if not keys:
        return {}
    query = urlencode({"keys": ",".join(keys), "useStrictDataTypes": "true"})
    payload = _session_request(
        session,
        path=f"/api/plugins/telemetry/DEVICE/{device_id}/values/timeseries?{query}",
        method="GET",
    )
    if not isinstance(payload, dict):
        raise ValueError(
            f"ThingsBoard latest timeseries for device {device_id} did not return an object"
        )

    values: dict[str, Any] = {}
    for key, rows in payload.items():
        if not isinstance(key, str) or not isinstance(rows, list) or not rows:
            continue
        row = rows[0]
        if not isinstance(row, dict) or row.get("value") is None:
            continue
        values[key] = row["value"]
    return values


def fetch_device_attributes(
    session: ThingsBoardSession,
    *,
    current_device_id: str,
    keys: Sequence[str],
) -> dict[str, Any]:
    """Fetch selected server-scope attributes for one device.

    Args:
        session: Authenticated ThingsBoard connection for the request.
        current_device_id: ThingsBoard device identifier.
        keys: Server-scope attribute names to request.

    Returns:
        Requested attributes indexed by their returned key.

    Raises:
        ValueError: If ThingsBoard does not return an attribute list.
    """

    payload = _session_request(
        session,
        path=(
            f"/api/plugins/telemetry/DEVICE/{current_device_id}"
            f"/values/attributes?keys={','.join(keys)}"
        ),
        method="GET",
    )
    if not isinstance(payload, list):
        raise ValueError(
            "ThingsBoard attribute values for device "
            f"{current_device_id} did not return a list"
        )

    attributes: dict[str, Any] = {}
    for item in payload:
        if not isinstance(item, dict):
            continue
        key = item.get("key")
        if isinstance(key, str):
            attributes[key] = item.get("value")
    return attributes


def device_id(device_info: dict[str, Any]) -> str | None:
    """Extract the identifier from a ThingsBoard device-info payload.

    Args:
        device_info: Device-info response item from ThingsBoard.

    Returns:
        Device identifier, or ``None`` when the response lacks a usable ID.
    """

    return _entity_id_from_value(device_info.get("id"))


def device_name(device_info: dict[str, Any]) -> str:
    """Extract the display name from a ThingsBoard device-info payload.

    Args:
        device_info: Device-info response item from ThingsBoard.

    Returns:
        Device name, or ``unknown-device`` when ThingsBoard omits it.
    """

    name = device_info.get("name")
    return name if isinstance(name, str) else "unknown-device"


def load_device_snapshot(config_path: Path, page_size: int) -> DeviceSnapshot:
    """Authenticate once and retrieve the tenant device-info snapshot.

    Args:
        config_path: Path to the ThingsBoard credentials configuration.
        page_size: Number of device records requested from each page.

    Returns:
        Authenticated session and all fetched device-info payloads.
    """

    session = _load_authenticated_session(config_path)
    device_infos = fetch_device_infos(session, page_size=page_size)
    return DeviceSnapshot(session=session, device_infos=device_infos)


__all__ = [
    "DeviceSnapshot",
    "device_id",
    "device_name",
    "fetch_device_attributes",
    "fetch_device_infos",
    "fetch_latest_timeseries_values",
    "fetch_timeseries_keys",
    "load_device_snapshot",
]
