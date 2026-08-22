"""Coverage for the ATMOS 41 rolling-rainfall calculated-field owner."""

from __future__ import annotations

import json
from typing import Any

import pytest

from dashboard.thingsboard import rolling_rainfall_calculated_field as rainfall
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession


def _session() -> ThingsBoardSession:
    return ThingsBoardSession(
        base_url="https://thingsboard.example",
        headers={},
        ssl_context=None,
        auth_mode="test",
        has_refresh_token=False,
    )


def test_desired_field_uses_parameterized_24_hour_rolling_sum() -> None:
    """Keep duration, retention limit, expression, and output persistence explicit."""
    payload = rainfall.desired_calculated_field()
    configuration = payload["configuration"]
    argument = configuration["arguments"]["rainfall"]

    assert payload["type"] == "SCRIPT"
    assert argument == {
        "refEntityKey": {
            "key": "atmos41Precipitation",
            "type": "TS_ROLLING",
        },
        "limit": 4000,
        "timeWindow": 86_400_000,
    }
    assert configuration["expression"] == 'return {"rainfall24h": rainfall.sum()};'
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


def test_reconcile_creates_only_after_capacity_and_expression_preflight(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject false 24-hour labels and test TBEL before mutating the tenant."""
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
            return {"maxDataPointsPerRollingArg": 4000}
        if path == "/api/calculatedField/testScript":
            return {"error": "", "output": json.dumps({"rainfall24h": 4.0})}
        if path.startswith("/api/calculatedField/DEVICE/"):
            return {"data": [], "hasNext": False}
        if path == "/api/calculatedField":
            return {**rainfall.desired_calculated_field(), "id": {"id": "field-id"}}
        raise AssertionError(path)

    monkeypatch.setattr(rainfall, "session_request", request)

    report, previous = rainfall.reconcile_calculated_field(_session(), apply=True)

    assert previous == []
    assert report["action"] == "created"
    assert report["calculatedFieldId"] == "field-id"
    assert [path for _method, path, _payload in calls] == [
        "/api/system/params",
        "/api/calculatedField/testScript",
        next(path for _method, path, _payload in calls if "/DEVICE/" in path),
        "/api/calculatedField",
    ]


def test_reconcile_refuses_tenant_capacity_below_field_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Do not silently truncate a high-frequency sensor's 24-hour window."""
    monkeypatch.setattr(
        rainfall,
        "session_request",
        lambda *_args, **_kwargs: {"maxDataPointsPerRollingArg": 1000},
    )

    with pytest.raises(ValueError, match="1000.*required 4000"):
        rainfall.reconcile_calculated_field(_session(), apply=False)


def test_reconcile_is_unchanged_when_live_contract_matches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep repeat execution idempotent without posting an identical field."""
    desired = rainfall.desired_calculated_field()

    def request(
        _session: ThingsBoardSession,
        *,
        path: str,
        method: str,
        payload: Any | None = None,
    ) -> Any:
        assert method in {"GET", "POST"}
        if path == "/api/system/params":
            return {"maxDataPointsPerRollingArg": 4000}
        if path == "/api/calculatedField/testScript":
            return {"error": "", "output": '{"rainfall24h":4.0}'}
        if path.startswith("/api/calculatedField/DEVICE/"):
            return {
                "data": [{**desired, "id": {"id": "field-id"}, "version": 1}],
                "hasNext": False,
            }
        raise AssertionError("unchanged reconcile must not save")

    monkeypatch.setattr(rainfall, "session_request", request)

    report, _previous = rainfall.reconcile_calculated_field(_session(), apply=True)

    assert report["action"] == "unchanged"
    assert report["calculatedFieldId"] == "field-id"
