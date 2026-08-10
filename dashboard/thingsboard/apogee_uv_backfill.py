"""Plan and execute missing-only Apogee SU-221 telemetry replay."""

from __future__ import annotations

import math
import re
import time
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime, timezone
from typing import Any

from dashboard.chirpstack.apogee_uv_contract import THINGSBOARD_DEVICE_NAME, UV_FIELD
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession
from dashboard.thingsboard.thingsboard_device_queries import device_id, fetch_device_infos
from dashboard.thingsboard.thingsboard_telemetry_batches import iter_telemetry_batches
from dashboard.thingsboard.thingsboard_telemetry_reads import (
    fetch_timeseries_rows,
    inclusive_time_ranges,
)
from dashboard.thingsboard.thingsboard_telemetry_writes import write_batch_with_retries


RAW_KEY = "data_data_sum"
TARGET_KEY = f"data_{UV_FIELD}"
ROW_LIMIT = 5000
UV_RESPONSE = re.compile(
    r"^[0-9A-Za-z]([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)(?:\s|$)"
)


def parse_uv_w_m2(raw_response: str) -> float | None:
    """Decode the first SU-221 measurement after its one-character address."""

    match = UV_RESPONSE.match(raw_response)
    if match is None:
        return None
    value = float(match.group(1))
    return value if math.isfinite(value) else None


def plan_missing_records(
    raw_rows: Iterable[Mapping[str, Any]],
    existing_rows: Iterable[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], int, int]:
    """Return timestamp-preserving records, invalid count, and present count."""

    existing: dict[int, float] = {}
    for row in existing_rows:
        timestamp = row.get("ts")
        try:
            value = float(row.get("value"))
        except (TypeError, ValueError):
            continue
        if not isinstance(timestamp, int) or not math.isfinite(value):
            continue
        previous = existing.setdefault(timestamp, value)
        if previous != value:
            raise ValueError(f"Conflicting existing UV values at {timestamp}")

    records: list[dict[str, Any]] = []
    invalid = 0
    present = 0
    seen_raw: dict[int, float] = {}
    for row in sorted(raw_rows, key=lambda item: item.get("ts", -1)):
        timestamp = row.get("ts")
        raw_response = row.get("value")
        if not isinstance(timestamp, int) or not isinstance(raw_response, str):
            invalid += 1
            continue
        value = parse_uv_w_m2(raw_response)
        if value is None:
            invalid += 1
            continue
        previous_raw = seen_raw.setdefault(timestamp, value)
        if previous_raw != value:
            raise ValueError(f"Conflicting raw UV values at {timestamp}")
        if timestamp in existing:
            if existing[timestamp] != value:
                raise ValueError(
                    f"Existing UV value conflicts with raw packet at {timestamp}: "
                    f"{existing[timestamp]} != {value}"
                )
            present += 1
            continue
        records.append({"ts": timestamp, "values": {TARGET_KEY: value}})
    return records, invalid, present


def resolve_device_id(session: ThingsBoardSession) -> str:
    """Resolve the exact ThingsBoard device by its stable display name."""

    matches = [
        item
        for item in fetch_device_infos(session, page_size=100)
        if item.get("name") == THINGSBOARD_DEVICE_NAME
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Expected one {THINGSBOARD_DEVICE_NAME} device, found {len(matches)}"
        )
    resolved = device_id(matches[0])
    if resolved is None:
        raise ValueError(f"{THINGSBOARD_DEVICE_NAME} has no ThingsBoard ID")
    return resolved


def first_raw_timestamp(session: ThingsBoardSession, *, current_device_id: str) -> int:
    """Return the earliest retained raw Apogee timestamp."""

    payload = fetch_timeseries_rows(
        session,
        device_id=current_device_id,
        keys=(RAW_KEY,),
        start_ts=1,
        end_ts=int(time.time() * 1000),
        limit=1,
    )
    rows = payload.get(RAW_KEY, [])
    if not rows or not isinstance(rows[0].get("ts"), int):
        raise ValueError(f"{THINGSBOARD_DEVICE_NAME} has no retained raw telemetry")
    return rows[0]["ts"]


def backfill_apogee_uv(
    session: ThingsBoardSession,
    *,
    current_device_id: str,
    start_ts: int,
    end_ts: int,
    chunk_ms: int,
    write_batch_size: int,
    max_write_attempts: int,
    write_retry_delay_seconds: float,
    apply: bool,
    report_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Reconcile every retained raw packet to one exact canonical timestamp."""

    if chunk_ms < 1:
        raise ValueError("chunk_ms must be positive")
    report: dict[str, Any] = {
        "schema_version": 1,
        "recorded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "device_id": current_device_id,
        "device_name": THINGSBOARD_DEVICE_NAME,
        "raw_key": RAW_KEY,
        "target_key": TARGET_KEY,
        "unit": "W/m2",
        "start_ts": start_ts,
        "end_ts": end_ts,
        "apply": apply,
        "chunks": 0,
        "raw_rows": 0,
        "invalid_raw_rows": 0,
        "invalid_raw_samples": [],
        "already_present_records": 0,
        "records_needing_backfill": 0,
        "written_records": 0,
        "write_retries": 0,
        "last_processed_ts": start_ts - 1,
        "failed_chunk_start_ts": None,
        "failed_chunk_end_ts": None,
        "failure": None,
        "complete": False,
    }
    target_path = f"/api/plugins/telemetry/DEVICE/{current_device_id}/timeseries/ANY"
    for chunk_start, chunk_end in inclusive_time_ranges(start_ts, end_ts, chunk_ms):
        try:
            payload = fetch_timeseries_rows(
                session,
                device_id=current_device_id,
                keys=(RAW_KEY, TARGET_KEY),
                start_ts=chunk_start,
                end_ts=chunk_end,
                limit=ROW_LIMIT,
            )
            raw_rows = payload.get(RAW_KEY, [])
            existing_rows = payload.get(TARGET_KEY, [])
            if len(raw_rows) >= ROW_LIMIT or len(existing_rows) >= ROW_LIMIT:
                raise ValueError(
                    f"ThingsBoard row limit reached in {chunk_start}-{chunk_end}; "
                    "use a smaller chunk"
                )
            records, invalid, present = plan_missing_records(raw_rows, existing_rows)
            report["chunks"] += 1
            report["raw_rows"] += len(raw_rows)
            report["invalid_raw_rows"] += invalid
            remaining_samples = 20 - len(report["invalid_raw_samples"])
            if remaining_samples > 0:
                report["invalid_raw_samples"].extend(
                    {
                        "ts": row.get("ts"),
                        "value": row.get("value"),
                    }
                    for row in raw_rows
                    if not isinstance(row.get("ts"), int)
                    or not isinstance(row.get("value"), str)
                    or parse_uv_w_m2(row["value"]) is None
                )
                report["invalid_raw_samples"] = report["invalid_raw_samples"][:20]
            report["already_present_records"] += present
            report["records_needing_backfill"] += len(records)
            if apply:
                for batch in iter_telemetry_batches(records, write_batch_size):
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
    report["complete"] = True
    if report_callback is not None:
        report_callback(report)
    return report


__all__ = [
    "RAW_KEY",
    "TARGET_KEY",
    "THINGSBOARD_DEVICE_NAME",
    "backfill_apogee_uv",
    "first_raw_timestamp",
    "parse_uv_w_m2",
    "plan_missing_records",
    "resolve_device_id",
]
