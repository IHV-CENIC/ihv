"""Read telemetry metadata, latest values, and bounded timeseries windows.

This module owns tenant-scoped telemetry-key discovery, latest-value reads, bounded timeseries
query construction, HTTP dispatch, response normalization, and inclusive window planning.
Domain workflows supply device IDs, keys, aggregation policy, and progress semantics without
importing transport helpers from one another.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from typing import Any
from urllib.parse import urlencode

from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession as _ThingsBoardSession,
    session_request as _session_request,
)


def inclusive_time_ranges(
    start_ts: int,
    end_ts: int,
    max_window_ms: int,
) -> Iterator[tuple[int, int]]:
    """Yield inclusive, non-overlapping windows covering one timestamp interval.

    Args:
        start_ts: First timestamp to include, in Unix milliseconds.
        end_ts: Final timestamp to include, in Unix milliseconds.
        max_window_ms: Maximum inclusive window width in milliseconds.

    Yields:
        Inclusive ``(start, end)`` ranges in ascending order.

    Raises:
        ValueError: If ``max_window_ms`` is not positive.
    """

    if max_window_ms < 1:
        raise ValueError("max_window_ms must be positive")
    cursor = start_ts
    while cursor <= end_ts:
        window_end = min(cursor + max_window_ms - 1, end_ts)
        yield cursor, window_end
        cursor = window_end + 1


def timeseries_path(
    *,
    device_id: str,
    keys: Iterable[str],
    start_ts: int,
    end_ts: int,
    limit: int,
    aggregation: str = "NONE",
    interval_ms: int | None = None,
) -> str:
    """Build one bounded ThingsBoard timeseries API path.

    Args:
        device_id: ThingsBoard device identifier.
        keys: Telemetry keys to request.
        start_ts: Inclusive lower timestamp in Unix milliseconds.
        end_ts: Inclusive upper timestamp in Unix milliseconds.
        limit: Maximum records returned per key.
        aggregation: ThingsBoard aggregation mode.
        interval_ms: Optional aggregation interval in milliseconds.

    Returns:
        Device-scoped API path with ascending result order.
    """

    query: dict[str, object] = {
        "keys": ",".join(keys),
        "startTs": start_ts,
        "endTs": end_ts,
    }
    if interval_ms is not None:
        query["interval"] = interval_ms
    query.update(
        {
            "limit": limit,
            "agg": aggregation,
            "orderBy": "ASC",
        }
    )
    return f"/api/plugins/telemetry/DEVICE/{device_id}/values/timeseries?{urlencode(query)}"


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


def fetch_timeseries(
    session: _ThingsBoardSession,
    *,
    device_id: str,
    keys: Iterable[str],
    start_ts: int,
    end_ts: int,
    limit: int,
    aggregation: str = "NONE",
    interval_ms: int | None = None,
) -> object:
    """Fetch one bounded ThingsBoard timeseries response.

    Args:
        session: Authenticated ThingsBoard session.
        device_id: ThingsBoard device identifier.
        keys: Telemetry keys to request.
        start_ts: Inclusive lower timestamp in Unix milliseconds.
        end_ts: Inclusive upper timestamp in Unix milliseconds.
        limit: Maximum records returned per key.
        aggregation: ThingsBoard aggregation mode.
        interval_ms: Optional aggregation interval in milliseconds.

    Returns:
        Decoded response payload from the tenant API.
    """

    return _session_request(
        session,
        path=timeseries_path(
            device_id=device_id,
            keys=keys,
            start_ts=start_ts,
            end_ts=end_ts,
            limit=limit,
            aggregation=aggregation,
            interval_ms=interval_ms,
        ),
        method="GET",
    )


def fetch_timeseries_rows(
    session: _ThingsBoardSession,
    *,
    device_id: str,
    keys: Iterable[str],
    start_ts: int,
    end_ts: int,
    limit: int,
) -> dict[str, list[dict[str, Any]]]:
    """Fetch unaggregated timeseries rows and discard malformed collections.

    Args:
        session: Authenticated ThingsBoard session.
        device_id: ThingsBoard device identifier.
        keys: Telemetry keys to request.
        start_ts: Inclusive lower timestamp in Unix milliseconds.
        end_ts: Inclusive upper timestamp in Unix milliseconds.
        limit: Maximum records returned per key.

    Returns:
        String-keyed telemetry rows; malformed keys and non-list collections are omitted.

    Raises:
        ValueError: If the tenant response is not an object.
    """

    payload = fetch_timeseries(
        session,
        device_id=device_id,
        keys=keys,
        start_ts=start_ts,
        end_ts=end_ts,
        limit=limit,
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard timeseries response is not an object")
    result: dict[str, list[dict[str, Any]]] = {}
    for key, rows in payload.items():
        if not isinstance(key, str) or not isinstance(rows, list):
            continue
        result[key] = [row for row in rows if isinstance(row, dict)]
    return result


__all__ = [
    "fetch_latest_timeseries_values",
    "fetch_timeseries",
    "fetch_timeseries_keys",
    "fetch_timeseries_rows",
    "inclusive_time_ranges",
    "timeseries_path",
]
