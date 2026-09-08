"""Project cached PurpleAir history and replay it to both telemetry sinks.

This module owns cache-to-telemetry adaptation, bounded idempotent retries, sink batching, and
credential-free replay accounting. Cache download and command dispatch remain in
:mod:`dashboard.purpleair.backfill_historical`.
"""

from __future__ import annotations

from collections.abc import Callable
import time
from functools import partial
from typing import Any

from dashboard.purpleair.api_telemetry import historical_telemetry_record
from dashboard.purpleair.historical_cache import cache_summary
from dashboard.purpleair.influxdb_sink import write_telemetry as _write_influxdb
from dashboard.thingsboard.thingsboard_device_telemetry import (
    upload_telemetry as _write_thingsboard,
)
from dashboard.thingsboard.thingsboard_telemetry_batches import iter_telemetry_batches


THINGSBOARD_BATCH_SIZE = 500
INFLUXDB_BATCH_SIZE = 1000
MAX_WRITE_ATTEMPTS = 4
WRITE_RETRY_DELAY_SECONDS = 2.0

RuntimeWriter = Callable[..., int]
Sleeper = Callable[[float], None]


def telemetry_records(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Adapt every cached non-null historical value without filtering channels.

    Args:
        payload: Validated PurpleAir history cache with tiered request rows.

    Returns:
        Canonical telemetry records sorted by unique millisecond timestamp.

    Raises:
        ValueError: If a request average, row collection, row, or timestamp is invalid.
    """

    records: list[dict[str, Any]] = []
    seen_timestamps: set[int] = set()
    sensor_index = payload["sensorIndex"]
    for request in payload["requests"]:
        average_minutes = request.get("average_minutes")
        rows = request.get("rows")
        if isinstance(average_minutes, bool) or not isinstance(average_minutes, int):
            raise ValueError("PurpleAir history cache has an invalid average")
        if not isinstance(rows, list):
            raise ValueError("PurpleAir history cache request has no rows")
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("PurpleAir history cache contains a malformed row")
            record = historical_telemetry_record(
                row,
                sensor_index=sensor_index,
                average_minutes=average_minutes,
            )
            timestamp = record["ts"]
            if timestamp in seen_timestamps:
                raise ValueError("PurpleAir history cache contains a duplicate timestamp")
            seen_timestamps.add(timestamp)
            records.append(record)
    records.sort(key=lambda record: record["ts"])
    return records


def _retry_write(
    operation: Callable[[], int],
    *,
    expected_count: int,
    sleep: Sleeper,
) -> tuple[int, int]:
    """Run one idempotent sink batch with bounded retry accounting.

    Args:
        operation: Sink write that returns its accepted record count.
        expected_count: Exact batch size the sink must accept.
        sleep: Delay implementation used between attempts.

    Returns:
        Accepted record count and zero-based successful attempt index (retries used).

    Raises:
        HTTPError: If the sink exhausts retries with an HTTP failure.
        URLError: If the sink exhausts retries with a transport failure.
        OSError: If the sink exhausts retries with a local I/O failure.
        ValueError: If the sink repeatedly accepts a partial batch.
    """

    for attempt in range(MAX_WRITE_ATTEMPTS):
        try:
            written = operation()
            if written != expected_count:
                raise ValueError(
                    f"PurpleAir sink accepted {written} records, expected {expected_count}"
                )
            return written, attempt
        except (OSError, ValueError):
            if attempt + 1 == MAX_WRITE_ATTEMPTS:
                raise
            sleep(WRITE_RETRY_DELAY_SECONDS * (attempt + 1))
    raise AssertionError("unreachable PurpleAir write retry state")


def _write_batches(
    records: list[dict[str, Any]],
    *,
    batch_size: int,
    prepare_batch: Callable[[list[dict[str, Any]]], Callable[[], int]],
    sleep: Sleeper,
) -> tuple[int, int]:
    """Bind each batch once, then accumulate accepted records and retries for one sink.

    Retries reuse the prepared operation so sink arguments stay fixed within each batch.
    """

    total_written = 0
    total_retries = 0
    for batch in iter_telemetry_batches(records, batch_size):
        written, retries = _retry_write(
            prepare_batch(batch),
            expected_count=len(batch),
            sleep=sleep,
        )
        total_written += written
        total_retries += retries
    return total_written, total_retries


def apply_backfill(
    *,
    cache: dict[str, Any],
    runtime: dict[str, str],
    influxdb_url: str | None = None,
    write_thingsboard: RuntimeWriter = _write_thingsboard,
    write_influxdb: RuntimeWriter = _write_influxdb,
    sleep: Sleeper = time.sleep,
) -> dict[str, Any]:
    """Write every cached record idempotently to ThingsBoard and InfluxDB.

    Args:
        cache: Validated credential-free PurpleAir history cache.
        runtime: Required ThingsBoard and InfluxDB endpoint credentials.
        influxdb_url: Optional direct InfluxDB endpoint override.
        write_thingsboard: ThingsBoard batch writer.
        write_influxdb: InfluxDB batch writer.
        sleep: Delay implementation used by bounded retries.

    Returns:
        Cache summary, replay range, accepted counts, and retry totals.

    Raises:
        ValueError: If runtime settings, cache records, or sink counts are invalid.
        HTTPError: If a ThingsBoard or InfluxDB write exhausts its retries.
        URLError: If a sink transport failure exhausts its retries.
        OSError: If a sink I/O failure exhausts its retries.
    """

    required = {
        "THINGSBOARD_URL",
        "THINGSBOARD_DEVICE_TOKEN",
        "INFLUXDB_URL",
        "INFLUXDB_ORG",
        "INFLUXDB_BUCKET",
        "INFLUXDB_TOKEN",
    }
    missing = sorted(name for name in required if not runtime.get(name))
    if missing:
        raise ValueError(f"PurpleAir runtime environment is missing: {', '.join(missing)}")
    records = telemetry_records(cache)
    if not records:
        raise ValueError("PurpleAir history cache contains no telemetry records")

    thingsboard_written, thingsboard_retries = _write_batches(
        records,
        batch_size=THINGSBOARD_BATCH_SIZE,
        prepare_batch=lambda batch: partial(
            write_thingsboard,
            thingsboard_url=runtime["THINGSBOARD_URL"],
            access_token=runtime["THINGSBOARD_DEVICE_TOKEN"],
            records=batch,
            batch_size=len(batch),
        ),
        sleep=sleep,
    )

    active_influxdb_url = influxdb_url or runtime["INFLUXDB_URL"]
    influxdb_written, influxdb_retries = _write_batches(
        records,
        batch_size=INFLUXDB_BATCH_SIZE,
        prepare_batch=lambda batch: partial(
            write_influxdb,
            influxdb_url=active_influxdb_url,
            org=runtime["INFLUXDB_ORG"],
            bucket=runtime["INFLUXDB_BUCKET"],
            token=runtime["INFLUXDB_TOKEN"],
            records=batch,
        ),
        sleep=sleep,
    )

    return {
        **cache_summary(cache),
        "firstRecordTimestampMs": records[0]["ts"],
        "lastRecordTimestampMs": records[-1]["ts"],
        "thingsboardWritten": thingsboard_written,
        "thingsboardRetries": thingsboard_retries,
        "influxdbWritten": influxdb_written,
        "influxdbRetries": influxdb_retries,
        "channelPolicy": "preserve-all-a-b-values",
    }


__all__ = [
    "WRITE_RETRY_DELAY_SECONDS",
    "apply_backfill",
    "telemetry_records",
]
