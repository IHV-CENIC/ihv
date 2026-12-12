"""Download and validate bounded PurpleAir historical API responses."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import asdict
from typing import Any

from sensors.transport.http_transport import get_json as _http_get_json
from sensors.purpleair.historical.cache import (
    CACHE_SCHEMA_VERSION as _CACHE_SCHEMA_VERSION,
)
from sensors.purpleair.historical.request_plan import (
    HistoryWindow as _HistoryWindow,
    history_url as _history_url,
)
from sensors.purpleair.source import _api_request_headers
from sensors.purpleair.request_contract import HISTORICAL_FIELDS as _HISTORICAL_FIELDS
from common.io.json_helpers import required_json_container as _required_json_container


API_REQUEST_INTERVAL_SECONDS = 1.1

_HistoryFetcher = Callable[[str, str], object]
_Sleeper = Callable[[float], None]


def _history_rows(payload: object, window: _HistoryWindow) -> list[dict[str, Any]]:
    """Normalize one unordered API response into validated timestamped rows.

    Args:
        payload: Decoded PurpleAir response with ``fields`` and row-oriented ``data``.
        window: Request interval used to validate aggregation edges.

    Returns:
        Timestamp-ordered rows strictly inside the requested interval.

    Raises:
        ValueError: If fields, rows, timestamps, or aggregation edges violate the request
            contract.
    """

    payload_object: dict[str, Any] = _required_json_container(
        payload,
        "response",
        dict,
        error_message="PurpleAir history response is not an object",
    )
    fields_error = "PurpleAir history response fields do not match the requested contract"
    fields: list[Any] = _required_json_container(
        payload_object.get("fields"),
        "fields",
        list,
        error_message=fields_error,
    )
    expected_fields = {"time_stamp", *_HISTORICAL_FIELDS}
    if (
        any(not isinstance(field, str) for field in fields)
        or len(fields) != len(expected_fields)
        or set(fields) != expected_fields
    ):
        raise ValueError(fields_error)
    data: list[Any] = _required_json_container(
        payload_object.get("data"),
        "data",
        list,
        error_message="PurpleAir history response has no data list",
    )
    rows: list[dict[str, Any]] = []
    for raw_row in data:
        if not isinstance(raw_row, list) or len(raw_row) != len(fields):
            raise ValueError("PurpleAir history response contains a malformed row")
        row = dict(zip(fields, raw_row, strict=True))
        timestamp = row["time_stamp"]
        if isinstance(timestamp, bool) or not isinstance(timestamp, int):
            raise ValueError("PurpleAir history row has an invalid timestamp")
        edge_seconds = window.average_minutes * 60
        if not (
            window.start_timestamp - edge_seconds
            <= timestamp
            < window.end_timestamp + edge_seconds
        ):
            raise ValueError("PurpleAir history row is outside its aggregation edge")
        if not window.start_timestamp <= timestamp < window.end_timestamp:
            continue
        rows.append(row)
    rows.sort(key=lambda row: row["time_stamp"])
    return rows


def download_history(
    *,
    api_key: str,
    sensor_index: int,
    windows: list[_HistoryWindow],
    fetch_json: _HistoryFetcher | None = None,
    sleep: _Sleeper = time.sleep,
) -> dict[str, Any]:
    """Download each planned request once while enforcing inter-request spacing.

    Args:
        api_key: PurpleAir API key used for every request.
        sensor_index: Non-negative PurpleAir sensor index embedded in each request.
        windows: Ordered non-overlapping request plan.
        fetch_json: Optional authenticated JSON reader used instead of production transport.
        sleep: Injectable delay used between API calls.

    Returns:
        Credential-free cache payload containing normalized rows per request window.

    Raises:
        ValueError: If credentials or windows are missing, a response violates the request
            contract, or request tiers return duplicate timestamps.
    """

    if not api_key:
        raise ValueError("PURPLEAIR_API_KEY is required")
    if not windows:
        raise ValueError("PurpleAir history plan has no request windows")
    headers = _api_request_headers(api_key)
    requests: list[dict[str, Any]] = []
    seen_timestamps: set[int] = set()
    for index, window in enumerate(windows):
        if index:
            sleep(API_REQUEST_INTERVAL_SECONDS)
        url = _history_url(sensor_index, window)
        payload = (
            fetch_json(url, api_key)
            if fetch_json is not None
            else _http_get_json(
                url,
                headers=headers,
                timeout_seconds=30,
            )
        )
        rows = _history_rows(payload, window)
        for row in rows:
            timestamp = row["time_stamp"]
            if timestamp in seen_timestamps:
                raise ValueError("PurpleAir history tiers returned a duplicate timestamp")
            seen_timestamps.add(timestamp)
        requests.append({**asdict(window), "rows": rows})
    return {
        "schemaVersion": _CACHE_SCHEMA_VERSION,
        "sensorIndex": sensor_index,
        "fields": list(_HISTORICAL_FIELDS),
        "requests": requests,
    }


__all__ = [
    "API_REQUEST_INTERVAL_SECONDS",
    "download_history",
]
