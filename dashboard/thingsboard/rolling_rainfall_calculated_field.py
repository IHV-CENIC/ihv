"""Reconcile the ATMOS 41 rolling rainfall calculated fields.

The source telemetry stores millimetres accumulated since the prior sensor reading.
ThingsBoard 4.3 rolling arguments retain those interval values by both age and point count;
this owner keeps the 24-hour and 10-day durations, point-limit preflight, TBEL expressions,
and immediate time-series outputs in one reviewable contract.
"""

from __future__ import annotations

import argparse
from collections import deque
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
from typing import Any

from dashboard.thingsboard.gdd_daily_contract import ATMOS41_DEVICE_ID
from dashboard.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH,
    load_authenticated_session,
)
from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession,
    session_request,
)
from dashboard.thingsboard.thingsboard_telemetry_batches import iter_telemetry_batches
from dashboard.thingsboard.thingsboard_telemetry_window_reads import (
    fetch_timeseries_rows,
    inclusive_time_ranges,
)
from dashboard.thingsboard.thingsboard_telemetry_writes import write_batch_with_retries
from scripts.json_helpers import write_json


SOURCE_KEY = "atmos41Precipitation"
DAY_MS = 24 * 60 * 60 * 1000
BACKFILL_WRITE_BATCH_SIZE = 500
BACKFILL_TARGET_READ_LIMIT = 5_000
TBEL_CF_CONTEXT_SIZE = 32
TBEL_ROLLING_ARGUMENT_OVERHEAD = 12
TBEL_ROLLING_POINT_SIZE = 32


@dataclass(frozen=True)
class RollingRainfallSpec:
    """Declare one persisted rolling-rainfall total."""

    calculated_field_name: str
    output_key: str
    rolling_window_ms: int
    rolling_point_limit: int

    @property
    def expression(self) -> str:
        """Return the source-timestamped TBEL sum expression for this output key."""

        return (
            'return {"ts": ctx.latestTs, "values": {'
            f'"{self.output_key}": rainfall.sum()'
            "}};"
        )


ROLLING_RAINFALL_SPECS = (
    RollingRainfallSpec(
        calculated_field_name="ATMOS 41 rolling 24-hour rainfall",
        output_key="rainfallRolling24h",
        rolling_window_ms=DAY_MS,
        rolling_point_limit=4_000,
    ),
    RollingRainfallSpec(
        calculated_field_name="ATMOS 41 rolling 10-day rainfall",
        output_key="rainfallRolling10d",
        rolling_window_ms=10 * DAY_MS,
        rolling_point_limit=40_000,
    ),
)
REQUIRED_TENANT_ROLLING_POINT_CAPACITY = max(
    spec.rolling_point_limit for spec in ROLLING_RAINFALL_SPECS
)
REQUIRED_TENANT_STATE_SIZE_KB = 1_024
REQUIRED_TBEL_MAX_TOTAL_ARGS_SIZE = (
    TBEL_CF_CONTEXT_SIZE
    + TBEL_ROLLING_ARGUMENT_OVERHEAD
    + REQUIRED_TENANT_ROLLING_POINT_CAPACITY * TBEL_ROLLING_POINT_SIZE
)


def desired_calculated_field(spec: RollingRainfallSpec) -> dict[str, Any]:
    """Return one canonical ThingsBoard 4.3 calculated-field payload."""

    return {
        "entityId": {"entityType": "DEVICE", "id": ATMOS41_DEVICE_ID},
        "type": "SCRIPT",
        "name": spec.calculated_field_name,
        "configuration": {
            "type": "SCRIPT",
            "arguments": {
                "rainfall": {
                    "refEntityKey": {
                        "key": SOURCE_KEY,
                        "type": "TS_ROLLING",
                    },
                    "limit": spec.rolling_point_limit,
                    "timeWindow": spec.rolling_window_ms,
                }
            },
            "expression": spec.expression,
            "output": {
                "type": "TIME_SERIES",
                "strategy": {
                    "type": "IMMEDIATE",
                    "ttl": 0,
                    "saveTimeSeries": True,
                    "saveLatest": True,
                    "sendWsUpdate": True,
                    "processCfs": True,
                },
            },
        },
    }


def desired_calculated_fields() -> tuple[dict[str, Any], ...]:
    """Return both canonical rolling-rainfall field payloads in duration order."""

    return tuple(desired_calculated_field(spec) for spec in ROLLING_RAINFALL_SPECS)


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

    windows = {spec.output_key: deque() for spec in ROLLING_RAINFALL_SPECS}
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


def fetch_device_calculated_fields(session: ThingsBoardSession) -> list[dict[str, Any]]:
    """Return every calculated field directly attached to the ATMOS 41 device."""

    payload = session_request(
        session,
        path=(
            f"/api/calculatedField/DEVICE/{ATMOS41_DEVICE_ID}"
            "?pageSize=100&page=0&sortProperty=name&sortOrder=ASC"
        ),
        method="GET",
    )
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError("ThingsBoard calculated-field list was not object-shaped page data")
    if payload.get("hasNext"):
        raise ValueError(
            "ATMOS 41 has more than 100 calculated fields; refusing partial reconcile"
        )
    fields = payload["data"]
    if not all(isinstance(field, dict) for field in fields):
        raise ValueError("ThingsBoard calculated-field page contains a non-object item")
    return fields


def validate_tenant_rolling_capacity(session: ThingsBoardSession) -> int:
    """Require the tenant profile to retain every field's complete point window."""

    payload = session_request(session, path="/api/system/params", method="GET")
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard system parameters were not object-shaped")
    capacity = payload.get("maxDataPointsPerRollingArg")
    if not isinstance(capacity, int):
        raise ValueError("ThingsBoard did not report maxDataPointsPerRollingArg")
    if capacity < REQUIRED_TENANT_ROLLING_POINT_CAPACITY:
        raise ValueError(
            "Tenant rolling-argument capacity "
            f"{capacity} is below the required "
            f"{REQUIRED_TENANT_ROLLING_POINT_CAPACITY} points"
        )
    return capacity


def test_expression(
    session: ThingsBoardSession,
    spec: RollingRainfallSpec,
) -> None:
    """Execute one checked-in rolling-sum expression in the live TBEL engine."""

    result = session_request(
        session,
        path="/api/calculatedField/testScript",
        method="POST",
        payload={
            "expression": spec.expression,
            "arguments": {
                "rainfall": {
                    "type": "TS_ROLLING",
                    "timeWindow": {"startTs": 0, "endTs": spec.rolling_window_ms},
                    "values": [
                        {"ts": 1000, "value": 1.25},
                        {"ts": 2000, "value": 2.75},
                    ],
                }
            },
        },
    )
    if not isinstance(result, dict) or result.get("error"):
        raise ValueError(
            "ThingsBoard rejected the rolling-rainfall expression "
            f"for {spec.output_key}: {result!r}"
        )
    try:
        output = json.loads(result["output"])
    except (KeyError, TypeError, json.JSONDecodeError) as error:
        raise ValueError(
            "ThingsBoard returned malformed calculated-field test output "
            f"for {spec.output_key}"
        ) from error
    expected = {
        "ts": 2000,
        "values": {spec.output_key: 4.0},
    }
    if output != expected:
        raise ValueError(
            f"Unexpected rolling-rainfall test output for {spec.output_key}: {output!r}"
        )


def _contract(payload: dict[str, Any]) -> dict[str, Any]:
    """Project a live calculated field onto repository-owned fields."""

    return {
        "entityId": payload.get("entityId"),
        "type": payload.get("type"),
        "name": payload.get("name"),
        "configuration": payload.get("configuration"),
    }


def _matching_field(
    fields: list[dict[str, Any]],
    *,
    name: str,
) -> dict[str, Any] | None:
    """Return the unique live calculated field with ``name``."""

    matches = [field for field in fields if field.get("name") == name]
    if len(matches) > 1:
        raise ValueError(f"Found {len(matches)} calculated fields named {name!r}")
    return matches[0] if matches else None


def _reconcile_one_field(
    session: ThingsBoardSession,
    *,
    spec: RollingRainfallSpec,
    fields: list[dict[str, Any]],
    apply: bool,
) -> dict[str, Any]:
    """Plan or apply one name-scoped calculated-field reconcile."""

    desired = desired_calculated_field(spec)
    current = _matching_field(fields, name=spec.calculated_field_name)
    if current is not None and _contract(current) == desired:
        saved = current
        action = "unchanged"
    elif not apply:
        saved = current or desired
        action = "would-update" if current else "would-create"
    else:
        request = desired
        if current is not None:
            request = {
                **desired,
                "id": current.get("id"),
                "version": current.get("version"),
            }
        result = session_request(
            session,
            path="/api/calculatedField",
            method="POST",
            payload=request,
        )
        if not isinstance(result, dict):
            raise ValueError("ThingsBoard calculated-field save returned no object")
        saved = result
        action = "updated" if current else "created"

    field_id = saved.get("id")
    return {
        "action": action,
        "calculatedFieldName": spec.calculated_field_name,
        "calculatedFieldId": field_id.get("id") if isinstance(field_id, dict) else None,
        "outputKey": spec.output_key,
        "rollingWindowMs": spec.rolling_window_ms,
        "rollingPointLimit": spec.rolling_point_limit,
        "expressionTest": "passed",
    }


def reconcile_calculated_fields(
    session: ThingsBoardSession,
    *,
    apply: bool,
    snapshot_path: Path | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Plan or apply both idempotent name-scoped calculated-field reconciles.

    When supplied, ``snapshot_path`` is written after all preflights and the live list read but
    before either calculated-field POST.
    """

    capacity = validate_tenant_rolling_capacity(session)
    for spec in ROLLING_RAINFALL_SPECS:
        test_expression(session, spec)
    fields = fetch_device_calculated_fields(session)
    if apply and snapshot_path is not None:
        write_json(
            snapshot_path,
            {"deviceId": ATMOS41_DEVICE_ID, "calculatedFields": fields},
        )

    reconciled = [
        _reconcile_one_field(
            session,
            spec=spec,
            fields=fields,
            apply=apply,
        )
        for spec in ROLLING_RAINFALL_SPECS
    ]
    report = {
        "apply": apply,
        "deviceId": ATMOS41_DEVICE_ID,
        "sourceKey": SOURCE_KEY,
        "tenantRollingPointCapacity": capacity,
        "requiredTenantRollingPointCapacity": REQUIRED_TENANT_ROLLING_POINT_CAPACITY,
        "requiredTenantStateSizeKBytes": REQUIRED_TENANT_STATE_SIZE_KB,
        "requiredTbelMaxTotalArgsSize": REQUIRED_TBEL_MAX_TOTAL_ARGS_SIZE,
        "calculatedFields": reconciled,
    }
    return report, fields


def main() -> int:
    """Reconcile the live fields with snapshot and report evidence on apply."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=THINGSBOARD_CREDENTIALS_PATH)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument(
        "--backfill-end-ts",
        type=int,
        help="Freeze the inclusive end timestamp for a missing-only rolling backfill.",
    )
    parser.add_argument("--backfill-window-days", type=int, default=7)
    parser.add_argument("--approved-backfill-plan-sha256")
    parser.add_argument("--approved-backfill-value-count", type=int)
    args = parser.parse_args()
    if args.apply and (args.snapshot is None or args.report is None):
        parser.error("--apply requires --snapshot and --report")
    if args.apply and args.backfill_end_ts is not None:
        if args.approved_backfill_plan_sha256 is None:
            parser.error("backfill apply requires --approved-backfill-plan-sha256")
        if args.approved_backfill_value_count is None:
            parser.error("backfill apply requires --approved-backfill-value-count")

    session = load_authenticated_session(args.config)
    backfill_records: list[dict[str, Any]] = []
    backfill_report: dict[str, Any] | None = None
    if args.backfill_end_ts is not None:
        backfill_records, backfill_report = plan_rolling_backfill(
            session,
            output_end_ts=args.backfill_end_ts,
            output_window_days=args.backfill_window_days,
        )
        if args.apply:
            if args.approved_backfill_plan_sha256 != backfill_report["planSha256"]:
                raise ValueError("Approved backfill plan SHA-256 does not match live plan")
            if args.approved_backfill_value_count != backfill_report["plannedValues"]:
                raise ValueError("Approved backfill value count does not match live plan")

    report, _fields = reconcile_calculated_fields(
        session,
        apply=args.apply,
        snapshot_path=args.snapshot,
    )
    if backfill_report is not None:
        backfill_report["apply"] = args.apply
        if args.apply:
            backfill_report.update(
                apply_rolling_backfill(
                    session,
                    records=backfill_records,
                    output_start_ts=backfill_report["outputStartTs"],
                    output_end_ts=backfill_report["outputEndTs"],
                )
            )
        else:
            backfill_report.update(
                {
                    "writtenRecords": 0,
                    "writtenValues": 0,
                    "writeRetries": 0,
                    "readbackMismatches": None,
                }
            )
        report["backfill"] = backfill_report
    if args.report is not None:
        write_json(args.report, report)
    print(json.dumps(report, indent=2))
    return 0


__all__ = [
    "DAY_MS",
    "BACKFILL_TARGET_READ_LIMIT",
    "BACKFILL_WRITE_BATCH_SIZE",
    "REQUIRED_TENANT_ROLLING_POINT_CAPACITY",
    "REQUIRED_TENANT_STATE_SIZE_KB",
    "REQUIRED_TBEL_MAX_TOTAL_ARGS_SIZE",
    "ROLLING_RAINFALL_SPECS",
    "SOURCE_KEY",
    "RollingRainfallSpec",
    "apply_rolling_backfill",
    "build_rolling_backfill_records",
    "desired_calculated_field",
    "desired_calculated_fields",
    "fetch_device_calculated_fields",
    "main",
    "plan_rolling_backfill",
    "reconcile_calculated_fields",
    "test_expression",
    "validate_tenant_rolling_capacity",
]


if __name__ == "__main__":
    raise SystemExit(main())
