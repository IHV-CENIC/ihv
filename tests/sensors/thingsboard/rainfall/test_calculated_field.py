"""Coverage for the ATMOS 41 rolling-rainfall calculated-field owner."""

from __future__ import annotations

import json
from typing import Any

import pytest

from sensors.thingsboard.rainfall import backfill
from sensors.thingsboard.rainfall import calculated_field as rainfall
from sensors.thingsboard.rainfall import contract as rainfall_contract
from sensors.thingsboard.gdd.daily_contract import DAY_MS
from sensors.thingsboard.thingsboard_transport import ThingsBoardSession
from tests.support.thingsboard_test_support import probe_session


def _session() -> ThingsBoardSession:
    """Build an authenticated ThingsBoard session for the calculated-field tests."""

    return probe_session(base_url="https://thingsboard.example", auth_mode="test", token=None)


def _desired_fields() -> tuple[dict[str, Any], ...]:
    """Return both canonical rolling-rainfall field payloads in duration order."""

    return tuple(
        rainfall_contract.desired_calculated_field(spec)
        for spec in rainfall_contract.ROLLING_RAINFALL_SPECS
    )


def _test_output(payload: dict[str, Any]) -> dict[str, str]:
    """Evaluate the calculated field expression and return the output it would store."""

    expression = payload["expression"]
    output_key = next(
        spec.output_key
        for spec in rainfall_contract.ROLLING_RAINFALL_SPECS
        if spec.output_key in expression
    )
    latest_ts = max(item["ts"] for item in payload["arguments"]["rainfall"]["values"])
    return {
        "error": "",
        "output": json.dumps({"ts": latest_ts, "values": {output_key: 4.0}}),
    }


def test_desired_fields_use_parameterized_24_hour_and_10_day_rolling_sums() -> None:
    """Keep duration, retention limit, expression, and output persistence explicit."""
    payloads = _desired_fields()

    assert [payload["name"] for payload in payloads] == [
        "ATMOS 41 rolling 24-hour rainfall",
        "ATMOS 41 rolling 10-day rainfall",
    ]
    assert rainfall_contract.REQUIRED_TENANT_ROLLING_POINT_CAPACITY == 40_000
    assert rainfall_contract.REQUIRED_TENANT_STATE_SIZE_KB == 1_024
    assert rainfall_contract.REQUIRED_TBEL_MAX_TOTAL_ARGS_SIZE == 1_280_044
    expected = (
        ("rainfallRolling24h", 86_400_000, 4_000),
        ("rainfallRolling10d", 864_000_000, 40_000),
    )
    for payload, (output_key, window_ms, point_limit) in zip(
        payloads,
        expected,
        strict=True,
    ):
        configuration = payload["configuration"]
        assert payload["type"] == "SCRIPT"
        assert configuration["arguments"]["rainfall"] == {
            "refEntityKey": {
                "key": "atmos41Precipitation",
                "type": "TS_ROLLING",
            },
            "limit": point_limit,
            "timeWindow": window_ms,
        }
        assert configuration["expression"] == (
            f'return {{"ts": ctx.latestTs, "values": {{"{output_key}": rainfall.sum()}}}};'
        )
        assert configuration["output"] == {
            "type": "TIME_SERIES",
            "strategy": {
                "type": "IMMEDIATE",
                "ttl": 0,
                "saveTimeSeries": True,
                "saveLatest": True,
                "sendWsUpdate": True,
                "processCfs": True,
            },
        }


def test_contract_and_backfill_owners_are_not_reexported_by_reconciler() -> None:
    """Keep callers on the direct owners instead of rebuilding the former aggregate."""

    assert not hasattr(rainfall, "build_rolling_backfill_records")
    assert not hasattr(rainfall, "plan_rolling_backfill")
    assert not hasattr(rainfall, "apply_rolling_backfill")


def test_backfill_records_are_source_timestamped_rolling_totals() -> None:
    """Calculate both windows at each source point in the requested output range."""
    day_ms = DAY_MS
    rows = [
        {"ts": 0, "value": "1.0"},
        {"ts": day_ms, "value": "2.0"},
        {"ts": day_ms + 1, "value": "4.0"},
    ]

    assert backfill.build_rolling_backfill_records(
        rows,
        output_start_ts=day_ms,
        output_end_ts=day_ms + 1,
    ) == [
        {
            "ts": day_ms,
            "values": {
                "rainfallRolling24h": 3.0,
                "rainfallRolling10d": 3.0,
            },
        },
        {
            "ts": day_ms + 1,
            "values": {
                "rainfallRolling24h": 6.0,
                "rainfallRolling10d": 7.0,
            },
        },
    ]


def test_backfill_plan_is_missing_only_and_hash_bound(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Skip equal target values and retain an immutable value-count approval seam."""
    day_ms = DAY_MS
    source = [
        {"ts": 0, "value": "1.0"},
        {"ts": day_ms, "value": "2.0"},
        {"ts": day_ms + 1, "value": "4.0"},
    ]
    monkeypatch.setattr(backfill, "_fetch_source_rows", lambda *_args, **_kwargs: source)
    monkeypatch.setattr(
        backfill,
        "_target_values",
        lambda *_args, **_kwargs: {(day_ms, "rainfallRolling24h"): 3.0},
    )

    records, report = backfill.plan_rolling_backfill(
        _session(),
        output_end_ts=day_ms + 1,
        output_window_days=1,
    )

    assert records[-1] == {
        "ts": day_ms + 1,
        "values": {
            "rainfallRolling24h": 6.0,
            "rainfallRolling10d": 7.0,
        },
    }
    assert report["alreadyMatchingValues"] == 1
    assert report["outputWindowDays"] == 1
    assert report["plannedRecords"] == 2
    assert report["plannedValues"] == 3
    assert len(report["planSha256"]) == 64
    assert report["writePolicy"] == "missing-only"


def test_reconcile_creates_only_after_capacity_and_expression_preflights(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test both TBEL expressions before mutating either live field."""
    calls: list[tuple[str, str, Any]] = []

    def request(
        _session: ThingsBoardSession,
        *,
        path: str,
        method: str,
        payload: Any | None = None,
    ) -> Any:
        calls.append((method, path, payload))
        if path == "/api/system/params":
            return {"maxDataPointsPerRollingArg": 40_000}
        if path == "/api/calculatedField/testScript":
            assert isinstance(payload, dict)
            return _test_output(payload)
        if path.startswith("/api/calculatedField/DEVICE/"):
            return {"data": [], "hasNext": False}
        if path == "/api/calculatedField":
            assert isinstance(payload, dict)
            output_key = next(
                spec.output_key
                for spec in rainfall_contract.ROLLING_RAINFALL_SPECS
                if spec.calculated_field_name == payload["name"]
            )
            return {**payload, "id": {"id": f"{output_key}-field-id"}}
        raise AssertionError(path)

    monkeypatch.setattr(rainfall, "session_request", request)

    report, previous = rainfall.reconcile_calculated_fields(_session(), apply=True)

    assert previous == []
    assert [field["action"] for field in report["calculatedFields"]] == [
        "created",
        "created",
    ]
    assert [field["calculatedFieldId"] for field in report["calculatedFields"]] == [
        "rainfallRolling24h-field-id",
        "rainfallRolling10d-field-id",
    ]
    assert report["requiredTenantStateSizeKBytes"] == 1_024
    assert report["requiredTbelMaxTotalArgsSize"] == 1_280_044
    assert [path for _method, path, _payload in calls] == [
        "/api/system/params",
        "/api/calculatedField/testScript",
        "/api/calculatedField/testScript",
        next(path for _method, path, _payload in calls if "/DEVICE/" in path),
        "/api/calculatedField",
        "/api/calculatedField",
    ]


def test_reconcile_refuses_tenant_capacity_below_longest_field_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Do not silently truncate the 10-day window at the old 24-hour capacity."""
    monkeypatch.setattr(
        rainfall,
        "session_request",
        lambda *_args, **_kwargs: {"maxDataPointsPerRollingArg": 4_000},
    )

    with pytest.raises(ValueError, match="4000.*required 40000"):
        rainfall.reconcile_calculated_fields(_session(), apply=False)


def test_reconcile_is_unchanged_when_both_live_contracts_match(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep repeat execution idempotent without posting either identical field."""
    desired = _desired_fields()

    def request(
        _session: ThingsBoardSession,
        *,
        path: str,
        method: str,
        payload: Any | None = None,
    ) -> Any:
        assert method in {"GET", "POST"}
        if path == "/api/system/params":
            return {"maxDataPointsPerRollingArg": 40_000}
        if path == "/api/calculatedField/testScript":
            assert isinstance(payload, dict)
            return _test_output(payload)
        if path.startswith("/api/calculatedField/DEVICE/"):
            return {
                "data": [
                    {**field, "id": {"id": f"field-{index}"}, "version": 1}
                    for index, field in enumerate(desired)
                ],
                "hasNext": False,
            }
        raise AssertionError("unchanged reconcile must not save")

    monkeypatch.setattr(rainfall, "session_request", request)

    report, _previous = rainfall.reconcile_calculated_fields(_session(), apply=True)

    assert [field["action"] for field in report["calculatedFields"]] == [
        "unchanged",
        "unchanged",
    ]
    assert [field["calculatedFieldId"] for field in report["calculatedFields"]] == [
        "field-0",
        "field-1",
    ]
