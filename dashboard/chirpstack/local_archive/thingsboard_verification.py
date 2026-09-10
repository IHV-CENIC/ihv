"""Verify archived source values in ThingsBoard before delivery can be settled.

Device identity must match the configured access token. Reads span the source timestamp,
then match it exactly; a zero-width query does not return stored ThingsBoard values.
"""

from __future__ import annotations

from functools import lru_cache
import math
from typing import Any
from urllib.parse import urlencode

from dashboard import http_transport
from dashboard.chirpstack.local_archive.delivery_contracts import ReplayItem
from dashboard.chirpstack.local_archive.payloads import thingsboard_telemetry


def is_stored(
    item: ReplayItem, *, server: str, device_token: str, api_key: str, device_id: str = ""
) -> bool:
    """Check every expected source value at the original millisecond timestamp.

    Args:
        item: Sanitized archive event to verify.
        server: Configured ThingsBoard server.
        device_token: Device credential used for delivery and identity validation.
        api_key: Tenant API key used only for storage reads.
        device_id: Optional stable identity for a renamed ThingsBoard device.

    Returns:
        Whether all source values match. Derived rule-chain fields are outside this check.

    Raises:
        ValueError: If credentials or device identity cannot be verified.
    """

    if not api_key:
        raise ValueError("ARCHIVE_THINGSBOARD_API_KEY is required for storage verification")
    device_id = _device_id(server, item.device_name, device_token, api_key, device_id)
    record = thingsboard_telemetry(item)[0]
    timestamp = record["ts"]
    expected = {key: value for key, value in record["values"].items() if value is not None}
    query = urlencode(
        {
            "keys": ",".join(expected),
            "startTs": timestamp - 1,
            "endTs": timestamp + 1,
            "agg": "NONE",
            "limit": 3,
        }
    )
    rows = _read(
        server, f"/api/plugins/telemetry/DEVICE/{device_id}/values/timeseries?{query}", api_key
    )
    if not isinstance(rows, dict):
        raise ValueError("ThingsBoard storage response is not an object")
    for row in rows.get("f_cnt", []):
        if row.get("ts") == timestamp and not _same_value(row.get("value"), item.f_cnt):
            raise ValueError("ThingsBoard source timestamp has a different packet counter")
    return all(
        any(
            row.get("ts") == timestamp and _same_value(row.get("value"), value)
            for row in rows.get(key, [])
            if isinstance(row, dict)
        )
        for key, value in expected.items()
    )


def _device_id(server: str, name: str, token: str, api_key: str, identifier: str = "") -> str:
    """Resolve a device only when its stored credential matches the delivery token."""

    if not identifier:
        identifier = _named_device_id(server, name, api_key)
    credentials = _read(server, f"/api/device/{identifier}/credentials", api_key)
    if (
        credentials.get("credentialsType") != "ACCESS_TOKEN"
        or credentials.get("credentialsId") != token
    ):
        raise ValueError("ThingsBoard device identity does not match the delivery credential")
    return str(identifier)


@lru_cache(maxsize=256)
def _named_device_id(server: str, name: str, api_key: str) -> str:
    """Cache the name lookup; credential validation remains live for every check."""

    device = _read(server, "/api/tenant/devices?" + urlencode({"deviceName": name}), api_key)
    return str(device["id"]["id"])


def _read(server: str, path: str, api_key: str) -> Any:
    """Read tenant data without placing the API key in the URL."""

    return http_transport.get_json(
        server.rstrip("/") + path,
        headers={"X-Authorization": f"ApiKey {api_key}"},
        timeout_seconds=10,
    )


def _same_value(actual: Any, expected: Any) -> bool:
    """Compare ThingsBoard string values without losing boolean or numeric meaning."""

    if isinstance(expected, bool):
        return str(actual).lower() == str(expected).lower()
    if isinstance(expected, (int, float)):
        try:
            if isinstance(expected, int):
                return float(actual) == expected
            return math.isclose(float(actual), expected, rel_tol=1e-9, abs_tol=1e-9)
        except (ValueError, TypeError):
            return False
    return str(actual) == str(expected)
