"""Read ATMOS 41 telemetry and orchestrate missing-only replay.

The pure packet and reconciliation contract lives in
:mod:`dashboard.thingsboard.atmos41_replay_planning`; shared bounded writes live in
:mod:`dashboard.thingsboard.thingsboard_telemetry_writes`. This owner coordinates read windows,
durable progress, and optional replay without taking CLI or temperature-audit responsibility.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable, Iterator
from typing import Any
from urllib.parse import urlencode

from dashboard.thingsboard.atmos41_replay_planning import (
    BACKFILL_KEYS as _BACKFILL_KEYS,
    DEVICE_ID as _DEVICE_ID,
    LEGACY_DELAY_TOLERANCE_MS as _LEGACY_DELAY_TOLERANCE_MS,
    RAW_KEY as _RAW_KEY,
    existing_timestamps as _existing_timestamps,
    matched_legacy_timestamps as _matched_legacy_timestamps,
    missing_backfill_records as _missing_backfill_records,
)
from dashboard.thingsboard.thingsboard_api import (
    ThingsBoardSession as _ThingsBoardSession,
    session_request as _session_request,
)
from dashboard.thingsboard.thingsboard_telemetry_writes import (
    batches as _batches,
    write_batch_with_retries as _write_batch_with_retries,
)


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


def timeseries_path(
    *,
    keys: Iterable[str],
    start_ts: int,
    end_ts: int,
    limit: int,
) -> str:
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
    return f"/api/plugins/telemetry/DEVICE/{_DEVICE_ID}/values/timeseries?{query}"


def fetch_timeseries(
    session: _ThingsBoardSession,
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

    payload = _session_request(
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
    payload = fetch_timeseries(
        session,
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

    for chunk_start, chunk_end in chunk_ranges(start_ts, end_ts, chunk_ms):
        try:
            padded_start = max(1, chunk_start - _LEGACY_DELAY_TOLERANCE_MS)
            padded_end = chunk_end + _LEGACY_DELAY_TOLERANCE_MS
            raw_payload = fetch_timeseries(
                session,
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
            existing_payload = fetch_timeseries(
                session,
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
                for batch in _batches(records, write_batch_size):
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
    "chunk_ranges",
    "fetch_timeseries",
    "first_raw_timestamp",
    "timeseries_path",
]
