"""Plan, apply, and verify missing-only rolling-rainfall telemetry repairs."""

from __future__ import annotations

from collections import deque
import hashlib
import json
import math
from typing import Any

from dashboard.thingsboard.gdd_daily_contract import ATMOS41_DEVICE_ID, DAY_MS
from dashboard.thingsboard.rolling_rainfall_contract import (
    ROLLING_RAINFALL_SPECS,
    SOURCE_KEY,
)
from dashboard.thingsboard.thingsboard_telemetry_batches import iter_telemetry_batches
from dashboard.thingsboard.thingsboard_telemetry_window_reads import (
    fetch_timeseries_rows,
    inclusive_time_ranges,
)
from dashboard.thingsboard.thingsboard_telemetry_writes import write_batch_with_retries
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession


BACKFILL_WRITE_BATCH_SIZE = 500
BACKFILL_TARGET_READ_LIMIT = 5_000


def build_rolling_backfill_records(
    source_rows: list[dict[str, Any]],
    *,
    output_start_ts: int,
    output_end_ts: int,
) -> list[dict[str, Any]]:
    """Calculate source-timestamped 24-hour and 10-day totals for one output range."""

    points: list[tuple[int, float]] = []
    seen_timestamps: set[int] = set()
    for row in source_rows:
        try:
            ts = int(row["ts"])
            value = float(row["value"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("Rainfall source telemetry contains a malformed row") from error
        if not math.isfinite(value):
            raise ValueError(f"Rainfall source telemetry is non-finite at {ts}")
        if ts in seen_timestamps:
            raise ValueError(f"Rainfall source telemetry repeats timestamp {ts}")
        seen_timestamps.add(ts)
        points.append((ts, value))
    points.sort()

    windows: dict[str, deque[tuple[int, float]]] = {
        spec.output_key: deque() for spec in ROLLING_RAINFALL_SPECS
    }
    totals = {spec.output_key: 0.0 for spec in ROLLING_RAINFALL_SPECS}
    records: list[dict[str, Any]] = []
    for ts, value in points:
        values: dict[str, float] = {}
        for spec in ROLLING_RAINFALL_SPECS:
            window = windows[spec.output_key]
            window.append((ts, value))
            totals[spec.output_key] += value
            cutoff = ts - spec.rolling_window_ms
            while window and window[0][0] < cutoff:
                _expired_ts, expired_value = window.popleft()
                totals[spec.output_key] -= expired_value
            values[spec.output_key] = totals[spec.output_key]
        if output_start_ts <= ts <= output_end_ts:
            records.append({"ts": ts, "values": values})
    return records


def _fetch_source_rows(
    session: ThingsBoardSession,
    *,
    start_ts: int,
    end_ts: int,
) -> list[dict[str, Any]]:
    """Fetch complete rainfall input in bounded, non-overlapping daily windows."""

    rows: list[dict[str, Any]] = []
    for window_start, window_end in inclusive_time_ranges(start_ts, end_ts, DAY_MS):
        window_rows = fetch_timeseries_rows(
            session,
            device_id=ATMOS41_DEVICE_ID,
            keys=(SOURCE_KEY,),
            start_ts=window_start,
            end_ts=window_end,
            limit=BACKFILL_TARGET_READ_LIMIT,
        ).get(SOURCE_KEY, [])
        if len(window_rows) == BACKFILL_TARGET_READ_LIMIT:
            raise ValueError(
                "Rainfall source query reached its per-day limit; refusing partial backfill"
            )
        rows.extend(window_rows)
    return rows


def _target_values(
    session: ThingsBoardSession,
    *,
    start_ts: int,
    end_ts: int,
) -> dict[tuple[int, str], float]:
    """Return existing rolling values in the bounded output range."""

    output_keys = tuple(spec.output_key for spec in ROLLING_RAINFALL_SPECS)
    values: dict[tuple[int, str], float] = {}
    for window_start, window_end in inclusive_time_ranges(start_ts, end_ts, DAY_MS):
        rows_by_key = fetch_timeseries_rows(
            session,
            device_id=ATMOS41_DEVICE_ID,
            keys=output_keys,
            start_ts=window_start,
            end_ts=window_end,
            limit=BACKFILL_TARGET_READ_LIMIT,
        )
        for key in output_keys:
            rows = rows_by_key.get(key, [])
            if len(rows) == BACKFILL_TARGET_READ_LIMIT:
                raise ValueError(
                    f"Rolling-rainfall target query for {key} reached its daily limit"
                )
            for row in rows:
                try:
                    values[(int(row["ts"]), key)] = float(row["value"])
                except (KeyError, TypeError, ValueError) as error:
                    raise ValueError(
                        f"Rolling-rainfall target telemetry for {key} is malformed"
                    ) from error
    return values


def plan_rolling_backfill(
    session: ThingsBoardSession,
    *,
    output_end_ts: int,
    output_window_days: int = 7,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Plan an exact, no-overwrite backfill for the saved dashboard range."""

    if output_window_days < 1:
        raise ValueError("Rolling-rainfall backfill window must be at least one day")
    output_start_ts = output_end_ts - output_window_days * DAY_MS + 1
    longest_window_ms = max(spec.rolling_window_ms for spec in ROLLING_RAINFALL_SPECS)
    source_start_ts = output_start_ts - longest_window_ms
    source_rows = _fetch_source_rows(
        session,
        start_ts=source_start_ts,
        end_ts=output_end_ts,
    )
    candidates = build_rolling_backfill_records(
        source_rows,
        output_start_ts=output_start_ts,
        output_end_ts=output_end_ts,
    )
    existing = _target_values(
        session,
        start_ts=output_start_ts,
        end_ts=output_end_ts,
    )

    records: list[dict[str, Any]] = []
    matching_values = 0
    conflicts: list[dict[str, Any]] = []
    for candidate in candidates:
        missing_values: dict[str, float] = {}
        for key, expected in candidate["values"].items():
            current = existing.get((candidate["ts"], key))
            if current is None:
                missing_values[key] = expected
            elif math.isclose(current, expected, rel_tol=0.0, abs_tol=1e-12):
                matching_values += 1
            else:
                conflicts.append({"key": key, "ts": candidate["ts"]})
        if missing_values:
            records.append({"ts": candidate["ts"], "values": missing_values})
    if conflicts:
        raise ValueError(
            f"Rolling-rainfall backfill found {len(conflicts)} existing value conflicts; "
            f"first conflict is {conflicts[0]['key']} at {conflicts[0]['ts']}"
        )

    plan_bytes = json.dumps(
        records,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    planned_values = sum(len(record["values"]) for record in records)
    report = {
        "outputStartTs": output_start_ts,
        "outputEndTs": output_end_ts,
        "outputWindowDays": output_window_days,
        "sourceStartTs": source_start_ts,
        "sourceRows": len(source_rows),
        "candidateRecords": len(candidates),
        "alreadyMatchingValues": matching_values,
        "plannedRecords": len(records),
        "plannedValues": planned_values,
        "planSha256": hashlib.sha256(plan_bytes).hexdigest(),
        "writePolicy": "missing-only",
    }
    return records, report


def apply_rolling_backfill(
    session: ThingsBoardSession,
    *,
    records: list[dict[str, Any]],
    output_start_ts: int,
    output_end_ts: int,
) -> dict[str, int]:
    """Write an approved plan in bounded batches and verify exact readback."""

    retries = 0
    path = f"/api/plugins/telemetry/DEVICE/{ATMOS41_DEVICE_ID}/timeseries/ANY"
    for batch in iter_telemetry_batches(records, BACKFILL_WRITE_BATCH_SIZE):
        batch_retries, failure = write_batch_with_retries(
            session,
            path=path,
            batch=batch,
            max_attempts=3,
            retry_delay_seconds=1.0,
        )
        retries += batch_retries
        if failure is not None:
            raise RuntimeError(f"Rolling-rainfall backfill failed: {failure}")

    actual = _target_values(
        session,
        start_ts=output_start_ts,
        end_ts=output_end_ts,
    )
    mismatches = 0
    for record in records:
        for key, expected in record["values"].items():
            current = actual.get((record["ts"], key))
            if current is None or not math.isclose(
                current,
                expected,
                rel_tol=0.0,
                abs_tol=1e-12,
            ):
                mismatches += 1
    if mismatches:
        raise RuntimeError(
            f"Rolling-rainfall backfill readback found {mismatches} mismatched values"
        )
    return {
        "writtenRecords": len(records),
        "writtenValues": sum(len(record["values"]) for record in records),
        "writeRetries": retries,
        "readbackMismatches": 0,
    }


__all__ = [
    "apply_rolling_backfill",
    "build_rolling_backfill_records",
    "plan_rolling_backfill",
]
