"""Reconcile the ATMOS 41 rolling-rainfall calculated fields.

ThingsBoard 4.3 rolling arguments retain interval rainfall values by both age and point count.
This owner performs capacity/expression preflights and idempotent live-field reconciliation;
the immutable payload contract and missing-only telemetry repair have direct owners.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from dashboard.thingsboard import rolling_rainfall_backfill
from dashboard.thingsboard import rolling_rainfall_contract as rainfall_contract
from dashboard.thingsboard.gdd_daily_contract import ATMOS41_DEVICE_ID
from dashboard.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH,
    load_authenticated_session,
)
from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession,
    session_request,
)
from scripts.json_helpers import emit_json_report, write_json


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
    if capacity < rainfall_contract.REQUIRED_TENANT_ROLLING_POINT_CAPACITY:
        raise ValueError(
            "Tenant rolling-argument capacity "
            f"{capacity} is below the required "
            f"{rainfall_contract.REQUIRED_TENANT_ROLLING_POINT_CAPACITY} points"
        )
    return capacity


def test_expression(
    session: ThingsBoardSession,
    spec: rainfall_contract.RollingRainfallSpec,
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
    spec: rainfall_contract.RollingRainfallSpec,
    fields: list[dict[str, Any]],
    apply: bool,
) -> dict[str, Any]:
    """Plan or apply one name-scoped calculated-field reconcile."""

    desired = rainfall_contract.desired_calculated_field(spec)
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
    for spec in rainfall_contract.ROLLING_RAINFALL_SPECS:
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
        for spec in rainfall_contract.ROLLING_RAINFALL_SPECS
    ]
    report = {
        "apply": apply,
        "deviceId": ATMOS41_DEVICE_ID,
        "sourceKey": rainfall_contract.SOURCE_KEY,
        "tenantRollingPointCapacity": capacity,
        "requiredTenantRollingPointCapacity": (
            rainfall_contract.REQUIRED_TENANT_ROLLING_POINT_CAPACITY
        ),
        "requiredTenantStateSizeKBytes": rainfall_contract.REQUIRED_TENANT_STATE_SIZE_KB,
        "requiredTbelMaxTotalArgsSize": rainfall_contract.REQUIRED_TBEL_MAX_TOTAL_ARGS_SIZE,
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
        backfill_records, backfill_report = rolling_rainfall_backfill.plan_rolling_backfill(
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
                rolling_rainfall_backfill.apply_rolling_backfill(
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
    emit_json_report(
        report,
        output_path=args.report,
        create_parents=False,
        sort_keys=False,
    )
    return 0


__all__ = [
    "fetch_device_calculated_fields",
    "main",
    "reconcile_calculated_fields",
    "test_expression",
    "validate_tenant_rolling_capacity",
]


if __name__ == "__main__":
    raise SystemExit(main())
