"""Plan, download, cache, and validate bounded PurpleAir historical API data."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import time
from typing import Any
from urllib.parse import urlencode

from dashboard.purpleair.source import PURPLEAIR_API_URL, get_api_json


SENSOR_CREATED_TIMESTAMP = 1751326578
FIRST_LIVE_TIMESTAMP = 1785782303
API_REQUEST_INTERVAL_SECONDS = 1.1
CACHE_SCHEMA_VERSION = 1

HISTORICAL_FIELDS = (
    "rssi",
    "uptime",
    "humidity",
    "temperature",
    "pressure",
    "pm1.0_cf_1_a",
    "pm1.0_cf_1_b",
    "pm2.5_cf_1_a",
    "pm2.5_cf_1_b",
    "pm10.0_cf_1_a",
    "pm10.0_cf_1_b",
    "pm1.0_atm_a",
    "pm1.0_atm_b",
    "pm2.5_atm_a",
    "pm2.5_atm_b",
    "pm10.0_atm_a",
    "pm10.0_atm_b",
)

HistoryFetcher = Callable[[str, str], object]
Sleeper = Callable[[float], None]


@dataclass(frozen=True)
class HistoryWindow:
    """One non-overlapping historical API request window."""

    average_minutes: int
    start_timestamp: int
    end_timestamp: int


def _split_windows(
    *,
    average_minutes: int,
    start_timestamp: int,
    end_timestamp: int,
    chunk_seconds: int,
) -> list[HistoryWindow]:
    """Split one resolution tier into bounded, adjacent requests."""

    windows: list[HistoryWindow] = []
    cursor = start_timestamp
    while cursor < end_timestamp:
        next_cursor = min(cursor + chunk_seconds, end_timestamp)
        windows.append(HistoryWindow(average_minutes, cursor, next_cursor))
        cursor = next_cursor
    return windows


def plan_history_windows(
    *,
    start_timestamp: int = SENSOR_CREATED_TIMESTAMP,
    end_timestamp: int = FIRST_LIVE_TIMESTAMP,
) -> list[HistoryWindow]:
    """Plan daily, hourly, then ten-minute history without gaps or overlap."""

    if start_timestamp < 0 or end_timestamp <= start_timestamp:
        raise ValueError("PurpleAir history requires an increasing non-negative range")
    day_seconds = 24 * 60 * 60
    ten_minute_start = max(start_timestamp, end_timestamp - 60 * day_seconds)
    hourly_start = max(start_timestamp, ten_minute_start - 180 * day_seconds)
    tiers = (
        (1440, start_timestamp, hourly_start, 365 * day_seconds),
        (60, hourly_start, ten_minute_start, 90 * day_seconds),
        (10, ten_minute_start, end_timestamp, 30 * day_seconds),
    )
    windows: list[HistoryWindow] = []
    for average, start, end, chunk in tiers:
        windows.extend(
            _split_windows(
                average_minutes=average,
                start_timestamp=start,
                end_timestamp=end,
                chunk_seconds=chunk,
            )
        )
    return windows


def history_url(sensor_index: int, window: HistoryWindow) -> str:
    """Build one field-bounded historical API URL."""

    if sensor_index < 0:
        raise ValueError("PurpleAir history requires a non-negative sensor index")
    query = urlencode(
        {
            "start_timestamp": window.start_timestamp,
            "end_timestamp": window.end_timestamp,
            "average": window.average_minutes,
            "fields": ",".join(HISTORICAL_FIELDS),
        }
    )
    return f"{PURPLEAIR_API_URL}/sensors/{sensor_index}/history?{query}"


def _history_rows(payload: object, window: HistoryWindow) -> list[dict[str, Any]]:
    """Normalize one unordered API response into validated timestamped rows."""

    if not isinstance(payload, dict):
        raise ValueError("PurpleAir history response is not an object")
    fields = payload.get("fields")
    data = payload.get("data")
    expected_fields = {"time_stamp", *HISTORICAL_FIELDS}
    if (
        not isinstance(fields, list)
        or any(not isinstance(field, str) for field in fields)
        or len(fields) != len(expected_fields)
        or set(fields) != expected_fields
    ):
        raise ValueError(
            "PurpleAir history response fields do not match the requested contract"
        )
    if not isinstance(data, list):
        raise ValueError("PurpleAir history response has no data list")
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
    windows: list[HistoryWindow],
    fetch_json: HistoryFetcher = get_api_json,
    sleep: Sleeper = time.sleep,
) -> dict[str, Any]:
    """Download each planned request once while enforcing inter-request spacing."""

    if not api_key:
        raise ValueError("PURPLEAIR_API_KEY is required")
    if not windows:
        raise ValueError("PurpleAir history plan has no request windows")
    requests: list[dict[str, Any]] = []
    seen_timestamps: set[int] = set()
    for index, window in enumerate(windows):
        if index:
            sleep(API_REQUEST_INTERVAL_SECONDS)
        payload = fetch_json(history_url(sensor_index, window), api_key)
        rows = _history_rows(payload, window)
        for row in rows:
            timestamp = row["time_stamp"]
            if timestamp in seen_timestamps:
                raise ValueError("PurpleAir history tiers returned a duplicate timestamp")
            seen_timestamps.add(timestamp)
        requests.append({**asdict(window), "rows": rows})
    return {
        "schemaVersion": CACHE_SCHEMA_VERSION,
        "sensorIndex": sensor_index,
        "fields": list(HISTORICAL_FIELDS),
        "requests": requests,
    }


def write_history_cache(path: Path, payload: dict[str, Any]) -> None:
    """Atomically persist one credential-free history cache with private permissions."""

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f"{path.suffix}.tmp")
    temporary.write_text(f"{json.dumps(payload, indent=2)}\n", encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(path)


def load_history_cache(path: Path, *, sensor_index: int) -> dict[str, Any]:
    """Load and validate the immutable inputs needed for replay."""

    if not path.is_file():
        raise ValueError(f"PurpleAir history cache does not exist: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("PurpleAir history cache is not an object")
    if payload.get("schemaVersion") != CACHE_SCHEMA_VERSION:
        raise ValueError("PurpleAir history cache schema is unsupported")
    if payload.get("sensorIndex") != sensor_index:
        raise ValueError("PurpleAir history cache belongs to a different sensor")
    if payload.get("fields") != list(HISTORICAL_FIELDS):
        raise ValueError("PurpleAir history cache fields do not match the active contract")
    requests = payload.get("requests")
    if not isinstance(requests, list) or not requests:
        raise ValueError("PurpleAir history cache has no requests")
    return payload


def cache_summary(payload: dict[str, Any]) -> dict[str, Any]:
    """Return credential-free row and resolution counts for operator review."""

    requests = payload["requests"]
    counts: dict[str, int] = {}
    timestamps: list[int] = []
    for request in requests:
        key = str(request["average_minutes"])
        counts[key] = counts.get(key, 0) + len(request["rows"])
        timestamps.extend(row["time_stamp"] for row in request["rows"])
    return {
        "sensorIndex": payload["sensorIndex"],
        "requestCount": len(requests),
        "rowCount": len(timestamps),
        "rowsByAverageMinutes": counts,
        "firstTimestamp": min(timestamps) if timestamps else None,
        "lastTimestamp": max(timestamps) if timestamps else None,
    }


__all__ = [
    "API_REQUEST_INTERVAL_SECONDS",
    "CACHE_SCHEMA_VERSION",
    "FIRST_LIVE_TIMESTAMP",
    "HISTORICAL_FIELDS",
    "HistoryWindow",
    "SENSOR_CREATED_TIMESTAMP",
    "cache_summary",
    "download_history",
    "history_url",
    "load_history_cache",
    "plan_history_windows",
    "write_history_cache",
]
