"""Orchestrate missing-only ATMOS 41 telemetry replay.

Packet decoding and missing-record planning live in
:mod:`dashboard.thingsboard.atmos41_replay_planning`; shifted historical-row matching lives in
:mod:`dashboard.thingsboard.atmos41_legacy_reconciliation`. Batching, authenticated reads, and
writes remain with their direct ThingsBoard owners. This module coordinates ATMOS-specific
durable progress and optional replay without taking CLI, transport, or temperature-audit
responsibility.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from dashboard.thingsboard.atmos41_legacy_reconciliation import (
    LEGACY_DELAY_TOLERANCE_MS as _LEGACY_DELAY_TOLERANCE_MS,
    matched_legacy_timestamps as _matched_legacy_timestamps,
)
from dashboard.thingsboard.atmos41_replay_planning import (
    BACKFILL_KEYS as _BACKFILL_KEYS,
    DEVICE_ID as _DEVICE_ID,
    RAW_KEY as _RAW_KEY,
    existing_timestamps as _existing_timestamps,
    missing_backfill_records as _missing_backfill_records,
)
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession as _ThingsBoardSession
from dashboard.thingsboard.thingsboard_telemetry_batches import (
    iter_telemetry_batches as _iter_telemetry_batches,
)
from dashboard.thingsboard.thingsboard_telemetry_reads import (
    fetch_timeseries_rows as _fetch_timeseries_rows,
    inclusive_time_ranges as _inclusive_time_ranges,
)
from dashboard.thingsboard.thingsboard_telemetry_writes import (
    write_batch_with_retries as _write_batch_with_retries,
)


def first_raw_timestamp(session: _ThingsBoardSession) -> int:
    """Return the earliest retained ATMOS raw-packet timestamp.

    Args:
        session: Authenticated ThingsBoard session.

    Returns:
        Earliest retained raw timestamp in Unix milliseconds.

    Raises:
        ValueError: If no valid retained raw timestamp exists.
    """

    now_ms = int(time.time() * 1000)
    payload = _fetch_timeseries_rows(
        session,
        device_id=_DEVICE_ID,
        keys=(_RAW_KEY,),
        start_ts=1,
        end_ts=now_ms,
        limit=1,
    )
    rows = payload.get(_RAW_KEY, [])
    if not rows or not isinstance(rows[0].get("ts"), int):
        raise ValueError("The ATMOS device has no retained raw data_data_sum telemetry")
    return rows[0]["ts"]


def backfill_atmos41(
    session: _ThingsBoardSession,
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
        "device_id": _DEVICE_ID,
        "raw_key": _RAW_KEY,
        "target_keys": list(_BACKFILL_KEYS),
        "start_ts": start_ts,
        "end_ts": end_ts,
        "apply": apply,
        "chunks": 0,
        "raw_rows": 0,
        "invalid_raw_rows": 0,
        "records_needing_backfill": 0,
        "values_needing_backfill": 0,
        "values_needing_backfill_by_key": {key: 0 for key in _BACKFILL_KEYS},
        "written_records": 0,
        "written_values": 0,
        "written_values_by_key": {key: 0 for key in _BACKFILL_KEYS},
        "write_retries": 0,
        "last_processed_ts": start_ts - 1,
        "failed_chunk_start_ts": None,
        "failed_chunk_end_ts": None,
        "failure": None,
        "complete": False,
    }
    target_path = f"/api/plugins/telemetry/DEVICE/{_DEVICE_ID}/timeseries/ANY"

    for chunk_start, chunk_end in _inclusive_time_ranges(start_ts, end_ts, chunk_ms):
        try:
            padded_start = max(1, chunk_start - _LEGACY_DELAY_TOLERANCE_MS)
            padded_end = chunk_end + _LEGACY_DELAY_TOLERANCE_MS
            raw_payload = _fetch_timeseries_rows(
                session,
                device_id=_DEVICE_ID,
                keys=(_RAW_KEY,),
                start_ts=padded_start,
                end_ts=padded_end,
                limit=5000,
            )
            padded_raw_rows = raw_payload.get(_RAW_KEY, [])
            raw_rows = [
                row
                for row in padded_raw_rows
                if isinstance(row.get("ts"), int) and chunk_start <= row["ts"] <= chunk_end
            ]
            existing_payload = _fetch_timeseries_rows(
                session,
                device_id=_DEVICE_ID,
                keys=_BACKFILL_KEYS,
                start_ts=padded_start,
                end_ts=padded_end,
                limit=5000,
            )
            records, invalid_rows = _missing_backfill_records(
                raw_rows,
                known_timestamps=_existing_timestamps(existing_payload),
                matched_legacy=_matched_legacy_timestamps(
                    padded_raw_rows,
                    existing_payload,
                ),
            )
            report["chunks"] += 1
            report["raw_rows"] += len(raw_rows)
            report["invalid_raw_rows"] += invalid_rows
            report["records_needing_backfill"] += len(records)
            report["values_needing_backfill"] += sum(
                len(record["values"]) for record in records
            )
            for record in records:
                for key in record["values"]:
                    report["values_needing_backfill_by_key"][key] += 1
            if apply:
                for batch in _iter_telemetry_batches(records, write_batch_size):
                    retries, failure = _write_batch_with_retries(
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
                    for record in batch:
                        for key in record["values"]:
                            report["written_values_by_key"][key] += 1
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
    "backfill_atmos41",
    "first_raw_timestamp",
]
