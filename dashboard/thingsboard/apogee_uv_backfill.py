"""Execute bounded missing-only Apogee SU-221 telemetry replay.

Pure packet decoding, conflict policy, and record planning belong to
:mod:`dashboard.thingsboard.apogee_uv_records`. This module owns ThingsBoard device discovery,
bounded range reads, batched writes, retry accounting, and resumable report state.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
import time
from typing import Any

from dashboard.chirpstack.apogee_uv_contract import THINGSBOARD_DEVICE_NAME
from dashboard.thingsboard import apogee_uv_records
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession
from dashboard.thingsboard.thingsboard_device_queries import device_id, fetch_device_infos
from dashboard.thingsboard.thingsboard_telemetry_batches import iter_telemetry_batches
from dashboard.thingsboard.thingsboard_telemetry_reads import (
    fetch_timeseries_rows,
    inclusive_time_ranges,
)
from dashboard.thingsboard.thingsboard_telemetry_writes import write_batch_with_retries


ROW_LIMIT = 5000


@dataclass(frozen=True)
class ApogeeBackfillSettings:
    """Configure chunking, bounded writes, retries, and dry-run behavior.

    Attributes:
        chunk_ms: Inclusive ThingsBoard read-window size in milliseconds.
        write_batch_size: Maximum canonical records per write.
        max_write_attempts: Maximum attempts for each idempotent batch.
        write_retry_delay_seconds: Delay between write attempts.
        apply: Whether to write planned records or only report them.
    """

    chunk_ms: int
    write_batch_size: int
    max_write_attempts: int
    write_retry_delay_seconds: float
    apply: bool


@dataclass(frozen=True)
class _ReplayChunkPlan:
    """Record one successfully planned replay chunk before any write."""

    raw_rows: int
    invalid_raw_rows: int
    invalid_raw_samples: list[dict[str, Any]]
    already_present_records: int
    records: list[dict[str, Any]]


def resolve_device_id(session: ThingsBoardSession) -> str:
    """Resolve the exact ThingsBoard device by its stable display name.

    Args:
        session: Authenticated ThingsBoard session.

    Returns:
        Stable ThingsBoard device identifier.

    Raises:
        ValueError: If the exact device is absent, duplicated, or missing an identifier.
    """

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
    """Return the earliest retained raw Apogee timestamp.

    Args:
        session: Authenticated ThingsBoard session.
        current_device_id: Exact Apogee ThingsBoard device identifier.

    Returns:
        Earliest retained raw telemetry timestamp in milliseconds.

    Raises:
        ValueError: If no retained raw telemetry exists.
    """

    payload = fetch_timeseries_rows(
        session,
        device_id=current_device_id,
        keys=(apogee_uv_records.RAW_KEY,),
        start_ts=1,
        end_ts=int(time.time() * 1000),
        limit=1,
    )
    rows = payload.get(apogee_uv_records.RAW_KEY, [])
    if not rows or not isinstance(rows[0].get("ts"), int):
        raise ValueError(f"{THINGSBOARD_DEVICE_NAME} has no retained raw telemetry")
    return rows[0]["ts"]


def _plan_chunk(
    session: ThingsBoardSession,
    *,
    current_device_id: str,
    chunk_start: int,
    chunk_end: int,
) -> _ReplayChunkPlan:
    """Read and plan one bounded ThingsBoard history chunk.

    Args:
        session: Authenticated ThingsBoard session.
        current_device_id: Exact Apogee ThingsBoard device identifier.
        chunk_start: Inclusive chunk start in milliseconds.
        chunk_end: Inclusive chunk end in milliseconds.

    Returns:
        Counts, invalid evidence, and missing records for the chunk.

    Raises:
        ValueError: If the safety row limit is reached or record values conflict.
    """

    payload = fetch_timeseries_rows(
        session,
        device_id=current_device_id,
        keys=(apogee_uv_records.RAW_KEY, apogee_uv_records.TARGET_KEY),
        start_ts=chunk_start,
        end_ts=chunk_end,
        limit=ROW_LIMIT,
    )
    raw_rows = payload.get(apogee_uv_records.RAW_KEY, [])
    existing_rows = payload.get(apogee_uv_records.TARGET_KEY, [])
    if len(raw_rows) >= ROW_LIMIT or len(existing_rows) >= ROW_LIMIT:
        raise ValueError(
            f"ThingsBoard row limit reached in {chunk_start}-{chunk_end}; use a smaller chunk"
        )
    records, invalid, present = apogee_uv_records.plan_missing_records(raw_rows, existing_rows)
    return _ReplayChunkPlan(
        raw_rows=len(raw_rows),
        invalid_raw_rows=invalid,
        invalid_raw_samples=apogee_uv_records.invalid_raw_samples(raw_rows, limit=20),
        already_present_records=present,
        records=records,
    )


def _initial_report(
    *,
    current_device_id: str,
    start_ts: int,
    end_ts: int,
    apply: bool,
) -> dict[str, Any]:
    """Build empty resumable replay state for one requested range.

    Args:
        current_device_id: Exact Apogee ThingsBoard device identifier.
        start_ts: Inclusive replay range start in milliseconds.
        end_ts: Inclusive replay range end in milliseconds.
        apply: Whether this pass may write planned records.

    Returns:
        Empty credential-free replay report state.
    """

    return {
        "schema_version": 1,
        "recorded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "device_id": current_device_id,
        "device_name": THINGSBOARD_DEVICE_NAME,
        "raw_key": apogee_uv_records.RAW_KEY,
        "target_key": apogee_uv_records.TARGET_KEY,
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


def _record_chunk_plan(report: dict[str, Any], plan: _ReplayChunkPlan) -> None:
    """Merge one successful plan into resumable aggregate report state.

    Args:
        report: Mutable aggregate replay report.
        plan: Successfully planned chunk evidence.

    Side Effects:
        Updates aggregate counts and retains at most 20 invalid samples.
    """

    report["chunks"] += 1
    report["raw_rows"] += plan.raw_rows
    report["invalid_raw_rows"] += plan.invalid_raw_rows
    remaining_samples = 20 - len(report["invalid_raw_samples"])
    report["invalid_raw_samples"].extend(plan.invalid_raw_samples[:remaining_samples])
    report["already_present_records"] += plan.already_present_records
    report["records_needing_backfill"] += len(plan.records)


def _write_records(
    session: ThingsBoardSession,
    *,
    current_device_id: str,
    records: list[dict[str, Any]],
    settings: ApogeeBackfillSettings,
    report: dict[str, Any],
) -> None:
    """Write one planned chunk while preserving incremental retry evidence.

    Args:
        session: Authenticated ThingsBoard session.
        current_device_id: Exact Apogee ThingsBoard device identifier.
        records: Timestamp-preserving missing telemetry records.
        settings: Batch and bounded retry policy.
        report: Mutable aggregate replay report.

    Raises:
        RuntimeError: If a batch exhausts its write attempts.

    Side Effects:
        Writes telemetry and updates accepted-record and retry counts.
    """

    target_path = f"/api/plugins/telemetry/DEVICE/{current_device_id}/timeseries/ANY"
    for batch in iter_telemetry_batches(records, settings.write_batch_size):
        retries, failure = write_batch_with_retries(
            session,
            path=target_path,
            batch=batch,
            max_attempts=settings.max_write_attempts,
            retry_delay_seconds=settings.write_retry_delay_seconds,
        )
        report["write_retries"] += retries
        if failure is not None:
            raise RuntimeError(failure)
        report["written_records"] += len(batch)


def backfill_apogee_uv(
    session: ThingsBoardSession,
    *,
    current_device_id: str,
    start_ts: int,
    end_ts: int,
    settings: ApogeeBackfillSettings,
    report_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Reconcile every retained raw packet to one exact canonical timestamp.

    Args:
        session: Authenticated ThingsBoard session.
        current_device_id: Exact Apogee ThingsBoard device identifier.
        start_ts: Inclusive replay range start in milliseconds.
        end_ts: Inclusive replay range end in milliseconds.
        settings: Chunking, write, retry, and dry-run policy.
        report_callback: Optional durable checkpoint callback.

    Returns:
        Credential-free resumable replay report.

    Raises:
        ValueError: If the configured chunk size is not positive.
    """

    if settings.chunk_ms < 1:
        raise ValueError("chunk_ms must be positive")
    report = _initial_report(
        current_device_id=current_device_id,
        start_ts=start_ts,
        end_ts=end_ts,
        apply=settings.apply,
    )
    for chunk_start, chunk_end in inclusive_time_ranges(start_ts, end_ts, settings.chunk_ms):
        try:
            plan = _plan_chunk(
                session,
                current_device_id=current_device_id,
                chunk_start=chunk_start,
                chunk_end=chunk_end,
            )
            _record_chunk_plan(report, plan)
            if settings.apply:
                _write_records(
                    session,
                    current_device_id=current_device_id,
                    records=plan.records,
                    settings=settings,
                    report=report,
                )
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
    "ApogeeBackfillSettings",
    "backfill_apogee_uv",
    "first_raw_timestamp",
    "resolve_device_id",
]
