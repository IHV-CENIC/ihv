"""Reconcile the ATMOS 41 rolling 24-hour rainfall calculated field.

The source telemetry stores millimetres accumulated since the prior sensor reading.
ThingsBoard 4.3 rolling arguments retain those interval values by both age and point count;
this owner keeps the 24-hour duration, point-limit preflight, TBEL expression, and immediate
time-series output in one reviewable contract.
"""

from __future__ import annotations

import argparse
import json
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
from scripts.json_helpers import write_json


CALCULATED_FIELD_NAME = "ATMOS 41 rolling 24-hour rainfall"
SOURCE_KEY = "atmos41Precipitation"
OUTPUT_KEY = "rainfall24h"
ROLLING_WINDOW_MS = 24 * 60 * 60 * 1000
ROLLING_POINT_LIMIT = 4000
EXPRESSION = f'return {{"{OUTPUT_KEY}": rainfall.sum()}};'


def desired_calculated_field() -> dict[str, Any]:
    """Return the canonical ThingsBoard 4.3 calculated-field payload."""

    return {
        "entityId": {"entityType": "DEVICE", "id": ATMOS41_DEVICE_ID},
        "type": "SCRIPT",
        "name": CALCULATED_FIELD_NAME,
        "configuration": {
            "type": "SCRIPT",
            "arguments": {
                "rainfall": {
                    "refEntityKey": {
                        "key": SOURCE_KEY,
                        "type": "TS_ROLLING",
                    },
                    "limit": ROLLING_POINT_LIMIT,
                    "timeWindow": ROLLING_WINDOW_MS,
                }
            },
            "expression": EXPRESSION,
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
    """Require the tenant profile to retain the field's complete point window."""

    payload = session_request(session, path="/api/system/params", method="GET")
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard system parameters were not object-shaped")
    capacity = payload.get("maxDataPointsPerRollingArg")
    if not isinstance(capacity, int):
        raise ValueError("ThingsBoard did not report maxDataPointsPerRollingArg")
    if capacity < ROLLING_POINT_LIMIT:
        raise ValueError(
            "Tenant rolling-argument capacity "
            f"{capacity} is below the required {ROLLING_POINT_LIMIT} points"
        )
    return capacity


def test_expression(session: ThingsBoardSession) -> None:
    """Execute the checked-in rolling-sum expression in the live TBEL engine."""

    result = session_request(
        session,
        path="/api/calculatedField/testScript",
        method="POST",
        payload={
            "expression": EXPRESSION,
            "arguments": {
                "rainfall": {
                    "type": "TS_ROLLING",
                    "timeWindow": {"startTs": 0, "endTs": ROLLING_WINDOW_MS},
                    "values": [
                        {"ts": 1000, "value": 1.25},
                        {"ts": 2000, "value": 2.75},
                    ],
                }
            },
        },
    )
    if not isinstance(result, dict) or result.get("error"):
        raise ValueError(f"ThingsBoard rejected the rolling-rainfall expression: {result!r}")
    try:
        output = json.loads(result["output"])
    except (KeyError, TypeError, json.JSONDecodeError) as error:
        raise ValueError(
            "ThingsBoard returned malformed calculated-field test output"
        ) from error
    if output != {OUTPUT_KEY: 4.0}:
        raise ValueError(f"Unexpected rolling-rainfall test output: {output!r}")


def _contract(payload: dict[str, Any]) -> dict[str, Any]:
    """Project a live calculated field onto repository-owned fields."""

    return {
        "entityId": payload.get("entityId"),
        "type": payload.get("type"),
        "name": payload.get("name"),
        "configuration": payload.get("configuration"),
    }


def reconcile_calculated_field(
    session: ThingsBoardSession,
    *,
    apply: bool,
    snapshot_path: Path | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Plan or apply an idempotent name-scoped calculated-field reconcile.

    When supplied, ``snapshot_path`` is written after all preflights and the live list read but
    before the calculated-field POST.
    """

    capacity = validate_tenant_rolling_capacity(session)
    test_expression(session)
    fields = fetch_device_calculated_fields(session)
    if apply and snapshot_path is not None:
        write_json(
            snapshot_path,
            {"deviceId": ATMOS41_DEVICE_ID, "calculatedFields": fields},
        )
    matches = [field for field in fields if field.get("name") == CALCULATED_FIELD_NAME]
    if len(matches) > 1:
        raise ValueError(
            f"Found {len(matches)} calculated fields named {CALCULATED_FIELD_NAME!r}"
        )

    desired = desired_calculated_field()
    current = matches[0] if matches else None
    current_matches = current is not None and _contract(current) == desired
    if current_matches:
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
    report = {
        "action": action,
        "apply": apply,
        "calculatedFieldName": CALCULATED_FIELD_NAME,
        "calculatedFieldId": field_id.get("id") if isinstance(field_id, dict) else None,
        "deviceId": ATMOS41_DEVICE_ID,
        "sourceKey": SOURCE_KEY,
        "outputKey": OUTPUT_KEY,
        "rollingWindowMs": ROLLING_WINDOW_MS,
        "rollingPointLimit": ROLLING_POINT_LIMIT,
        "tenantRollingPointCapacity": capacity,
        "expressionTest": "passed",
    }
    return report, fields


def main() -> int:
    """Reconcile the live field with snapshot and report evidence on apply."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=THINGSBOARD_CREDENTIALS_PATH)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.apply and (args.snapshot is None or args.report is None):
        parser.error("--apply requires --snapshot and --report")

    session = load_authenticated_session(args.config)
    report, _fields = reconcile_calculated_field(
        session,
        apply=args.apply,
        snapshot_path=args.snapshot,
    )
    if args.report is not None:
        write_json(args.report, report)
    print(json.dumps(report, indent=2))
    return 0


__all__ = [
    "CALCULATED_FIELD_NAME",
    "EXPRESSION",
    "OUTPUT_KEY",
    "ROLLING_POINT_LIMIT",
    "ROLLING_WINDOW_MS",
    "SOURCE_KEY",
    "desired_calculated_field",
    "fetch_device_calculated_fields",
    "main",
    "reconcile_calculated_field",
    "test_expression",
    "validate_tenant_rolling_capacity",
]


if __name__ == "__main__":
    raise SystemExit(main())
