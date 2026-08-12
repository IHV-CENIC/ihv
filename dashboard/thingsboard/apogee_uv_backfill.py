"""Execute bounded missing-only Apogee SU-221 telemetry replay.

Pure packet decoding belongs to :mod:`dashboard.thingsboard.apogee_uv_records`, while device
discovery and bounded history planning belong to
:mod:`dashboard.thingsboard.apogee_uv_replay_sources`. This module owns batched writes, retry
accounting, and resumable report state.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from dashboard.chirpstack.apogee_uv_contract import THINGSBOARD_DEVICE_NAME
from dashboard.thingsboard import apogee_uv_records
from dashboard.thingsboard import apogee_uv_replay_sources
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession
from dashboard.thingsboard.thingsboard_telemetry_batches import iter_telemetry_batches
from dashboard.thingsboard.thingsboard_telemetry_window_reads import inclusive_time_ranges
from dashboard.thingsboard.thingsboard_telemetry_writes import write_batch_with_retries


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


def _record_chunk_plan(
    report: dict[str, Any],
    plan: apogee_uv_replay_sources.ApogeeReplayChunkPlan,
) -> None:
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
            plan = apogee_uv_replay_sources.plan_replay_chunk(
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
]
