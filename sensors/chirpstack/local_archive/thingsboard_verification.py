"""Verify archived source values in ThingsBoard before delivery can be settled.

Device identity must match the configured access token. Reads span the source timestamp,
then match it exactly; a zero-width query does not return stored ThingsBoard values.
Leading-zero decimal text requires an exact prefixed companion as well as the original key.
"""

from __future__ import annotations

from functools import lru_cache
import json
import math
import time
from typing import Any
from urllib.parse import urlencode

from sensors.transport import http_transport
from sensors.chirpstack.local_archive.delivery_contracts import ReplayItem
from sensors.chirpstack.local_archive.payloads import (
    EXACT_NUMERIC_TEXT_PREFIX,
    leading_zero_decimal_text,
    thingsboard_telemetry,
)


def is_stored(
    item: ReplayItem,
    *,
    server: str,
    device_token: str,
    api_key: str,
    device_id: str = "",
    wait_seconds: float = 0,
) -> bool:
    """Check every expected source value at the original millisecond timestamp.

    Args:
        item: Sanitized archive event to verify.
        server: Configured ThingsBoard server.
        device_token: Device credential used for delivery and identity validation.
        api_key: Tenant API key used only for storage reads.
        device_id: Optional stable identity for a renamed ThingsBoard device.
        wait_seconds: Storage visibility wait after identity checks, up to two seconds.

    Returns:
        Whether all source values match. Derived rule-chain fields are outside this check.

    Raises:
        ValueError: If credentials or device identity cannot be verified.
    """

    if not math.isfinite(wait_seconds) or not 0 <= wait_seconds <= 2:
        raise ValueError("ThingsBoard storage wait must be within 0 to 2 seconds")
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
    started = time.monotonic()
    deadline = started + wait_seconds if wait_seconds else None
    polls = 0
    while True:
        remaining = deadline - time.monotonic() if deadline is not None else 10.0
        if remaining <= 0:
            return False
        rows = _read(
            server,
            f"/api/plugins/telemetry/DEVICE/{device_id}/values/timeseries?{query}",
            api_key,
            timeout_seconds=min(10.0, remaining),
        )
        polls += 1
        if not isinstance(rows, dict):
            raise ValueError("ThingsBoard storage response is not an object")
        for row in rows.get("f_cnt", []):
            if row.get("ts") == timestamp and not _same_value(row.get("value"), item.f_cnt):
                raise ValueError("ThingsBoard source timestamp has a different packet counter")
        if all(
            _source_value_is_stored(rows.get(key, []), key, value, timestamp, expected)
            for key, value in expected.items()
        ):
            if polls > 1:
                print(
                    json.dumps(
                        {
                            "thingsboardStorageVisibility": {
                                "initialReadMissing": True,
                                "polls": polls,
                                "verified": True,
                                "elapsedSeconds": round(time.monotonic() - started, 3),
                            }
                        }
                    ),
                    flush=True,
                )
            return True
        if deadline is None:
            return False
        pause = min(0.2, max(0.0, deadline - time.monotonic()))
        if pause <= 0:
            return False
        time.sleep(pause)


def _source_value_is_stored(
    rows: object,
    key: str,
    value: Any,
    timestamp: int,
    expected: dict[str, Any],
) -> bool:
    """Require the original key and a lossless companion when storage strips zeroes."""

    if not isinstance(rows, list):
        return False
    exact_rows = [row for row in rows if isinstance(row, dict) and row.get("ts") == timestamp]
    if any(_same_value(row.get("value"), value) for row in exact_rows):
        return True
    companion_key = f"{EXACT_NUMERIC_TEXT_PREFIX}{key}"
    if companion_key not in expected or not leading_zero_decimal_text(value):
        return False
    normalized = value.lstrip("0") or "0"
    return any(str(row.get("value")) == normalized for row in exact_rows)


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


def _read(server: str, path: str, api_key: str, *, timeout_seconds: float = 10) -> Any:
    """Read tenant data without placing the API key in the URL."""

    return http_transport.get_json(
        server.rstrip("/") + path,
        headers={"X-Authorization": f"ApiKey {api_key}"},
        timeout_seconds=timeout_seconds,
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
