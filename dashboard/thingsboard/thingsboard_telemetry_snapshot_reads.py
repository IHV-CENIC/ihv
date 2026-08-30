"""Read telemetry keys and latest values for one ThingsBoard device.

This module owns non-windowed telemetry discovery and latest-value normalization. Inventory and
GIS workflows supply device IDs and requested keys without depending on historical read policy.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from urllib.parse import urlencode

from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession as _ThingsBoardSession,
    session_object_request as _session_object_request,
    session_request as _session_request,
)


def fetch_timeseries_keys(
    session: _ThingsBoardSession,
    *,
    device_id: str,
) -> list[str]:
    """Fetch the sorted telemetry keys exposed by one device.

    Args:
        session: Authenticated ThingsBoard connection for the request.
        device_id: ThingsBoard device identifier.

    Returns:
        String telemetry keys in sorted order.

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
    session: _ThingsBoardSession,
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
    payload = _session_object_request(
        session,
        path=f"/api/plugins/telemetry/DEVICE/{device_id}/values/timeseries?{query}",
        method="GET",
        error_message=(
            f"ThingsBoard latest timeseries for device {device_id} did not return an object"
        ),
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


__all__ = ["fetch_latest_timeseries_values", "fetch_timeseries_keys"]
