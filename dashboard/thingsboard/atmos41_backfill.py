"""Plan and apply missing ATMOS 41 telemetry from retained Dragino raw packets.

The normalizer began producing the full R0! field set after the station had already accumulated
``data_data_sum`` history. This owner decodes those packets, reconciles existing derived
telemetry, and optionally writes only absent values at their original timestamps. CLI concerns
remain in :mod:`dashboard.thingsboard.backfill_atmos41_telemetry`.
"""

from __future__ import annotations

import math
import re
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

from dashboard.thingsboard.thingsboard_api import (
    ThingsBoardSession,
    session_request,
)


DEVICE_ID = "a4302a80-afca-11f0-b774-495d95d2e440"
RAW_KEY = "data_data_sum"
BACKFILL_KEYS = (
    "atmos41Precipitation",
    "Strikes",
    "StrikeDistance",
    "gustWindSpeed",
    "vaporPressure",
    "atmosphericPressure",
    "relativeHumidityFraction",
    "relativeHumidity",
    "humiditySensorTemperature",
    "xOrientation",
    "yOrientation",
    "northWindSpeed",
    "eastWindSpeed",
)
SIGNED_NUMBER = re.compile(r"[+-](?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")


def parse_atmos41_r0(raw_response: str) -> dict[str, float] | None:
    """Decode the backfill-owned Gen2 fields from one signed R0! response.

    Args:
        raw_response: Retained Dragino ``data_data_sum`` response containing signed fields.

    Returns:
        Derived telemetry keyed by ThingsBoard field name, or ``None`` when the packet lacks
        the complete finite Gen2 field set.
    """

    tokens = SIGNED_NUMBER.findall(raw_response)
    if len(tokens) < 17:
        return None
    values = [float(token) for token in tokens]
    if not all(math.isfinite(value) for value in values):
        return None

    relative_humidity_fraction = values[10]
    return {
        "atmos41Precipitation": values[1],
        "Strikes": values[2],
        "StrikeDistance": values[3],
        "gustWindSpeed": values[6],
        "vaporPressure": values[8],
        "atmosphericPressure": values[9],
        "relativeHumidityFraction": relative_humidity_fraction,
        "relativeHumidity": math.floor(relative_humidity_fraction * 10000 + 0.5) / 100,
        "humiditySensorTemperature": values[11],
        "xOrientation": values[12],
        "yOrientation": values[13],
        "northWindSpeed": values[15],
        "eastWindSpeed": values[16],
    }


def chunk_ranges(start_ts: int, end_ts: int, chunk_ms: int) -> Iterator[tuple[int, int]]:
    """Yield inclusive, non-overlapping ranges covering one requested interval.

    Args:
        start_ts: First timestamp to include, in Unix milliseconds.
        end_ts: Final timestamp to include, in Unix milliseconds.
        chunk_ms: Maximum inclusive range width in milliseconds.

    Yields:
        Inclusive ``(start, end)`` ranges in ascending order.
    """

    if start_ts > end_ts:
        return
    cursor = start_ts
    while cursor <= end_ts:
        chunk_end = min(cursor + chunk_ms - 1, end_ts)
        yield cursor, chunk_end
        cursor = chunk_end + 1


def timeseries_path(*, keys: Iterable[str], start_ts: int, end_ts: int, limit: int) -> str:
    """Build a bounded raw-timeseries request for the configured ATMOS device.

    Args:
        keys: Telemetry keys to request.
        start_ts: Inclusive lower timestamp in Unix milliseconds.
        end_ts: Inclusive upper timestamp in Unix milliseconds.
        limit: Maximum records returned per key.

    Returns:
        ThingsBoard API path with an unaggregated, ascending range query.
    """

    query = urlencode(
        {
            "keys": ",".join(keys),
            "startTs": start_ts,
            "endTs": end_ts,
            "limit": limit,
            "agg": "NONE",
            "orderBy": "ASC",
        }
    )
    return f"/api/plugins/telemetry/DEVICE/{DEVICE_ID}/values/timeseries?{query}"


def fetch_timeseries(
    session: ThingsBoardSession,
    *,
    keys: Iterable[str],
    start_ts: int,
    end_ts: int,
    limit: int,
) -> dict[str, list[dict[str, Any]]]:
    """Fetch one bounded telemetry range and normalize its row collections.

    Args:
        session: Authenticated ThingsBoard session.
        keys: Telemetry keys to request.
        start_ts: Inclusive lower timestamp in Unix milliseconds.
        end_ts: Inclusive upper timestamp in Unix milliseconds.
        limit: Maximum records returned per key.

    Returns:
        String-keyed telemetry rows; malformed keys and non-list collections are omitted.

    Raises:
        ValueError: If the tenant response is not an object.
    """

    payload = session_request(
        session,
        path=timeseries_path(
            keys=keys,
            start_ts=start_ts,
            end_ts=end_ts,
            limit=limit,
        ),
        method="GET",
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard timeseries response is not an object")
    result: dict[str, list[dict[str, Any]]] = {}
    for key, rows in payload.items():
        if not isinstance(key, str) or not isinstance(rows, list):
            continue
        result[key] = [row for row in rows if isinstance(row, dict)]
    return result


def existing_timestamps(payload: Mapping[str, list[dict[str, Any]]]) -> dict[str, set[int]]:
    """Index already-persisted backfill values by key and exact timestamp.

    Args:
        payload: Existing ThingsBoard rows grouped by telemetry key.

    Returns:
        Every backfill key mapped to its set of valid integer timestamps.
    """

    timestamps = {key: set() for key in BACKFILL_KEYS}
    for key in BACKFILL_KEYS:
        for row in payload.get(key, []):
            timestamp = row.get("ts")
            if isinstance(timestamp, int):
                timestamps[key].add(timestamp)
    return timestamps


def missing_backfill_records(
    raw_rows: Iterable[Mapping[str, Any]],
    *,
    known_timestamps: Mapping[str, set[int]],
) -> tuple[list[dict[str, Any]], int]:
    """Build writes for absent derived values without replacing existing telemetry.

    Args:
        raw_rows: Retained raw ATMOS packets with ``ts`` and ``value`` fields.
        known_timestamps: Existing timestamps grouped by each derived telemetry key.

    Returns:
        Timestamp-ordered write records and the number of malformed raw rows skipped.
    """

    records_by_timestamp: dict[int, dict[str, float]] = {}
    invalid_rows = 0
    for row in raw_rows:
        timestamp = row.get("ts")
        raw_response = row.get("value")
        if not isinstance(timestamp, int) or not isinstance(raw_response, str):
            invalid_rows += 1
            continue
        measurements = parse_atmos41_r0(raw_response)
        if measurements is None:
            invalid_rows += 1
            continue
        missing_values = {
            key: value
            for key, value in measurements.items()
            if timestamp not in known_timestamps.get(key, set())
        }
        if missing_values:
            records_by_timestamp.setdefault(timestamp, {}).update(missing_values)
    records = [
        {"ts": timestamp, "values": values}
        for timestamp, values in sorted(records_by_timestamp.items())
    ]
    return records, invalid_rows


def batches(records: list[dict[str, Any]], batch_size: int) -> Iterator[list[dict[str, Any]]]:
    """Yield bounded batches of timestamped write records.

    Args:
        records: Timestamped ThingsBoard write records.
        batch_size: Maximum records per batch.

    Yields:
        Consecutive batches that preserve input order.

    Raises:
        ValueError: If ``batch_size`` is not positive.
    """

    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    for offset in range(0, len(records), batch_size):
        yield records[offset : offset + batch_size]


def write_batch_with_retries(
    session: ThingsBoardSession,
    *,
    path: str,
    batch: list[dict[str, Any]],
    max_attempts: int,
    retry_delay_seconds: float,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[int, str | None]:
    """Write one batch with bounded exponential retry for transport failures.

    Args:
        session: Authenticated ThingsBoard session.
        path: Telemetry write API path.
        batch: Timestamped records to write.
        max_attempts: Total allowed attempts, including the initial request.
        retry_delay_seconds: Base delay multiplied exponentially after each failure.
        sleep: Delay callback, replaceable by tests.

    Returns:
        Retry count and an optional terminal error summary.

    Raises:
        ValueError: If the attempt count is not positive or the delay is negative.
    """

    if max_attempts < 1:
        raise ValueError("max_attempts must be positive")
    if retry_delay_seconds < 0:
        raise ValueError("retry_delay_seconds must not be negative")

    for attempt in range(1, max_attempts + 1):
        try:
            session_request(session, path=path, method="POST", payload=batch)
        except (HTTPError, URLError, OSError) as error:
            if attempt == max_attempts:
                return attempt - 1, f"{type(error).__name__}: {error}"
            sleep(retry_delay_seconds * (2 ** (attempt - 1)))
        else:
            return attempt - 1, None
    raise AssertionError("write retry loop exited unexpectedly")


def first_raw_timestamp(session: ThingsBoardSession) -> int:
    """Return the earliest retained ATMOS raw-packet timestamp.

    Args:
        session: Authenticated ThingsBoard session.

    Returns:
        Earliest retained raw timestamp in Unix milliseconds.

    Raises:
        ValueError: If no valid retained raw timestamp exists.
    """

    now_ms = int(time.time() * 1000)
    payload = fetch_timeseries(
        session,
        keys=(RAW_KEY,),
        start_ts=1,
        end_ts=now_ms,
        limit=1,
    )
    rows = payload.get(RAW_KEY, [])
    if not rows or not isinstance(rows[0].get("ts"), int):
        raise ValueError("The ATMOS device has no retained raw data_data_sum telemetry")
    return rows[0]["ts"]


def backfill_atmos41(
    session: ThingsBoardSession,
    *,
    start_ts: int,
    end_ts: int,
    chunk_ms: int,
    write_batch_size: int,
    max_write_attempts: int,
    write_retry_delay_seconds: float,
    apply: bool,
    report_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Plan or apply an idempotent raw-packet replay over one time interval.

    Each successful chunk advances ``last_processed_ts`` and invokes ``report_callback``.
    A failed chunk records its bounds and error, invokes the callback, and returns an
    incomplete report so the caller can resume from durable progress.

    Args:
        session: Authenticated ThingsBoard session.
        start_ts: First source timestamp to reconcile, in Unix milliseconds.
        end_ts: Final source timestamp to reconcile, in Unix milliseconds.
        chunk_ms: Maximum inclusive read-window width in milliseconds.
        write_batch_size: Maximum timestamped records per write request.
        max_write_attempts: Total attempts allowed for each write batch.
        write_retry_delay_seconds: Base exponential retry delay.
        apply: Whether to write missing values; false performs a dry-run plan.
        report_callback: Optional durable progress callback invoked after every chunk and at
            completion or failure.

    Returns:
        JSON-compatible replay report containing counts, progress, and terminal state.

    Raises:
        ValueError: If ``chunk_ms`` is not positive.
    """

    if chunk_ms < 1:
        raise ValueError("chunk_ms must be positive")
    report: dict[str, Any] = {
        "device_id": DEVICE_ID,
        "raw_key": RAW_KEY,
        "target_keys": list(BACKFILL_KEYS),
        "start_ts": start_ts,
        "end_ts": end_ts,
        "apply": apply,
        "chunks": 0,
        "raw_rows": 0,
        "invalid_raw_rows": 0,
        "records_needing_backfill": 0,
        "values_needing_backfill": 0,
        "written_records": 0,
        "written_values": 0,
        "write_retries": 0,
        "last_processed_ts": start_ts - 1,
        "failed_chunk_start_ts": None,
        "failed_chunk_end_ts": None,
        "failure": None,
        "complete": False,
    }
    target_path = f"/api/plugins/telemetry/DEVICE/{DEVICE_ID}/timeseries/ANY"

    for chunk_start, chunk_end in chunk_ranges(start_ts, end_ts, chunk_ms):
        try:
            raw_payload = fetch_timeseries(
                session, keys=(RAW_KEY,), start_ts=chunk_start, end_ts=chunk_end, limit=5000
            )
            raw_rows = raw_payload.get(RAW_KEY, [])
            existing_payload = fetch_timeseries(
                session, keys=BACKFILL_KEYS, start_ts=chunk_start, end_ts=chunk_end, limit=5000
            )
            records, invalid_rows = missing_backfill_records(
                raw_rows, known_timestamps=existing_timestamps(existing_payload)
            )
            report["chunks"] += 1
            report["raw_rows"] += len(raw_rows)
            report["invalid_raw_rows"] += invalid_rows
            report["records_needing_backfill"] += len(records)
            report["values_needing_backfill"] += sum(
                len(record["values"]) for record in records
            )
            if apply:
                for batch in batches(records, write_batch_size):
                    retries, failure = write_batch_with_retries(
                        session,
                        path=target_path,
                        batch=batch,
                        max_attempts=max_write_attempts,
                        retry_delay_seconds=write_retry_delay_seconds,
                    )
                    report["write_retries"] += retries
                    if failure is not None:
                        raise RuntimeError(failure)
                    report["written_records"] += len(batch)
                    report["written_values"] += sum(len(record["values"]) for record in batch)
        except Exception as error:
            report["failed_chunk_start_ts"] = chunk_start
            report["failed_chunk_end_ts"] = chunk_end
            report["failure"] = f"{type(error).__name__}: {error}"
            if report_callback is not None:
                report_callback(report)
            return report
        report["last_processed_ts"] = chunk_end
        if report_callback is not None:
            report_callback(report)
        print(
            f"processed through {chunk_end}: {report['written_records']} records, "
            f"{report['written_values']} values written",
            flush=True,
        )
    report["complete"] = True
    if report_callback is not None:
        report_callback(report)
    return report


__all__ = [
    "BACKFILL_KEYS",
    "DEVICE_ID",
    "RAW_KEY",
    "backfill_atmos41",
    "batches",
    "chunk_ranges",
    "existing_timestamps",
    "fetch_timeseries",
    "first_raw_timestamp",
    "missing_backfill_records",
    "parse_atmos41_r0",
    "timeseries_path",
    "write_batch_with_retries",
]
