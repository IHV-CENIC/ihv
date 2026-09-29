"""Read bounded historical telemetry windows from ThingsBoard.

This module owns inclusive window planning, device-timeseries query construction, authenticated
dispatch, and row normalization. Replay, audit, and GDD workflows supply their domain-specific
keys, aggregation policy, and progress semantics.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any
from urllib.parse import urlencode

from sensors.thingsboard.thingsboard_transport import (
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

    Raw reads extend the query by one millisecond on each side. ThingsBoard returns no
    rows for equal start and end timestamps, so the caller filters the extra rows.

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

    raw = aggregation == "NONE"
    query: dict[str, object] = {
        "keys": ",".join(keys),
        "startTs": start_ts - 1 if raw else start_ts,
        "endTs": end_ts + 1 if raw else end_ts,
    }
    if interval_ms is not None:
        query["interval"] = interval_ms
    query.update(
        {
            "limit": limit + 2 if raw else limit,
            "agg": aggregation,
            "orderBy": "ASC",
        }
    )
    return f"/api/plugins/telemetry/DEVICE/{device_id}/values/timeseries?{urlencode(query)}"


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

    payload = _session_request(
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
    if aggregation != "NONE" or not isinstance(payload, dict):
        return payload
    return {
        key: [
            row
            for row in rows
            if isinstance(row, dict)
            and type(row.get("ts")) is int
            and start_ts <= row["ts"] <= end_ts
        ][:limit]
        if isinstance(rows, list)
        else rows
        for key, rows in payload.items()
    }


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


def fetch_complete_timeseries_rows(
    session: _ThingsBoardSession,
    *,
    device_id: str,
    keys: Iterable[str],
    start_ts: int,
    end_ts: int,
    limit: int,
) -> dict[str, list[dict[str, Any]]]:
    """Split saturated raw windows so a capped response cannot hide stored rows.

    A response at the per-key limit may contain more rows than the server returned.
    Split that inclusive window until every key is below the limit. If a one-ms
    window still reaches the limit, fail rather than call the result complete.
    """

    if limit < 1:
        raise ValueError("ThingsBoard row limit must be positive")
    if end_ts < start_ts:
        raise ValueError("ThingsBoard read end precedes start")
    requested_keys = tuple(dict.fromkeys(keys))
    result: dict[str, list[dict[str, Any]]] = {key: [] for key in requested_keys}
    if not requested_keys:
        return result
    pending = [(start_ts, end_ts)]
    while pending:
        window_start, window_end = pending.pop()
        rows = fetch_timeseries_rows(
            session,
            device_id=device_id,
            keys=requested_keys,
            start_ts=window_start,
            end_ts=window_end,
            limit=limit,
        )
        if any(len(rows.get(key, [])) >= limit for key in requested_keys):
            if window_start == window_end:
                raise ValueError(
                    f"ThingsBoard row limit reached at {window_start} milliseconds"
                )
            midpoint = window_start + (window_end - window_start) // 2
            pending.extend(((midpoint + 1, window_end), (window_start, midpoint)))
            continue
        for key in requested_keys:
            result[key].extend(rows.get(key, []))
    return result


__all__ = [
    "fetch_complete_timeseries_rows",
    "fetch_timeseries",
    "fetch_timeseries_rows",
    "inclusive_time_ranges",
    "timeseries_path",
]
