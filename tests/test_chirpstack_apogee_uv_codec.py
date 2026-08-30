"""Protect the active Apogee runtime and retired codec-migration boundaries."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import dashboard.chirpstack.apogee_uv_runtime_sources as runtime_sources
import dashboard.chirpstack.audit_apogee_uv as audit_owner
from dashboard.chirpstack.apogee_uv_contract import (
    CHIRPSTACK_DEVICE_NAME,
    CHIRPSTACK_DEV_EUI,
    THINGSBOARD_DEVICE_NAME,
    UV_FIELD,
)
from dashboard.chirpstack.audit_apogee_uv import (
    INFLUX_MEASUREMENT,
    THINGSBOARD_FIELD,
    correlate_runtime,
)


def test_deployed_codec_migration_helpers_stay_absent() -> None:
    """Keep completed SE0X and Apogee old-codec transformations retired."""

    retired_sources = (
        Path("dashboard/chirpstack/se0x_codec_compatibility.py"),
        Path("dashboard/chirpstack/sync_apogee_uv_codec.py"),
    )

    assert all(not source.exists() for source in retired_sources)


def test_live_provider_readers_have_one_direct_owner() -> None:
    """Keep provider acquisition out of the pure audit-correlation owner."""

    reader_names = [
        "influx_write_probe",
        "latest_chirpstack_uplink",
        "latest_thingsboard_telemetry",
    ]

    assert runtime_sources.__all__ == reader_names
    assert audit_owner.__all__ == [
        "INFLUX_MEASUREMENT",
        "THINGSBOARD_FIELD",
        "correlate_runtime",
    ]
    assert all(not hasattr(audit_owner, name) for name in reader_names)


def test_latest_chirpstack_uplink_selects_newest_valid_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Select retained uplinks by event time while ignoring unrelated rows."""

    captured: dict[str, object] = {}
    stream = [
        SimpleNamespace(description="join", body="{}"),
        SimpleNamespace(description="up", body=json.dumps({"other": "invalid"})),
        SimpleNamespace(
            description="up",
            body=json.dumps({"time": "2026-08-04T06:44:49Z", "fCnt": 10}),
        ),
        SimpleNamespace(
            description="up",
            body=json.dumps({"time": "2026-08-04T06:44:50Z", "fCnt": 11}),
        ),
    ]

    class _FakeClient:
        """Capture the retained-event request and return fixture rows."""

        def stream_device_events(
            self,
            dev_eui: str,
            *,
            timeout: float,
        ) -> list[SimpleNamespace]:
            """Return the deterministic retained-event stream."""

            captured.update(dev_eui=dev_eui, timeout=timeout)
            return stream

    monkeypatch.setattr(runtime_sources, "ChirpStackClient", lambda _settings: _FakeClient())
    settings = SimpleNamespace(metadata=(("authorization", "Bearer test"),))

    latest = runtime_sources.latest_chirpstack_uplink(settings, timeout_seconds=2.5)

    assert latest["fCnt"] == 11
    assert captured["timeout"] == 2.5
    assert captured["dev_eui"] == CHIRPSTACK_DEV_EUI


def test_latest_thingsboard_telemetry_reads_canonical_device(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Resolve the named ThingsBoard device before requesting its latest keys."""

    session = object()
    captured: dict[str, object] = {}
    expected = {"f_cnt": [{"ts": 1, "value": 8}]}
    monkeypatch.setattr(runtime_sources, "load_authenticated_session", lambda _path: session)
    monkeypatch.setattr(
        runtime_sources,
        "fetch_device_infos",
        lambda current, *, page_size: (
            [
                {"name": "another-device"},
                {"name": THINGSBOARD_DEVICE_NAME},
            ]
            if current is session and page_size == 100
            else []
        ),
    )
    monkeypatch.setattr(
        runtime_sources,
        "entity_id_from_item",
        lambda item: "apogee-id" if item.get("name") == THINGSBOARD_DEVICE_NAME else None,
    )

    def _request(current: object, *, path: str, method: str) -> dict[str, Any]:
        """Capture the direct latest-timeseries request."""

        captured.update(session=current, path=path, method=method)
        return expected

    monkeypatch.setattr(runtime_sources, "session_request", _request)

    payload = runtime_sources.latest_thingsboard_telemetry(tmp_path / "tb.yaml")

    assert payload == expected
    assert captured["session"] is session
    assert captured["method"] == "GET"
    assert captured["path"] == (
        "/api/plugins/telemetry/DEVICE/apogee-id/values/timeseries?"
        "keys=data_data_sum%2Cdata_uv_a_irradiance_w_m2%2Cf_cnt&"
        "useStrictDataTypes=true"
    )


def test_influx_write_probe_uses_target_integration_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Probe exactly the configured SDI-12-LS integration without a write."""

    target = SimpleNamespace(token="secret")
    synchronizer = SimpleNamespace(
        influxdb_integrations=lambda: [
            ("other", SimpleNamespace(token="other")),
            ("SDI-12-LS", target),
        ]
    )
    captured: dict[str, object] = {}
    monkeypatch.setattr(
        runtime_sources,
        "ChirpStackIntegrationClient",
        lambda _settings: synchronizer,
    )

    def _probe(integration: object, *, token: str) -> int:
        """Capture the selected integration and credential."""

        captured.update(integration=integration, token=token)
        return 204

    monkeypatch.setattr(runtime_sources, "probe_v2_token", _probe)

    assert runtime_sources.influx_write_probe(SimpleNamespace()) == 204
    assert captured == {"integration": target, "token": "secret"}


def test_runtime_correlation_proves_thingsboard_and_reports_influx_block() -> None:
    """Retain current Apogee sink correlation without migration-era codec fixtures."""

    timestamp = "2026-08-04T06:44:50.123456789+00:00"
    timestamp_ms = 1_785_825_890_187
    raw = "0-0.0058 57\r8R6\r\n"
    report = correlate_runtime(
        chirpstack={
            "time": timestamp,
            "fCnt": 76278,
            "deviceInfo": {
                "deviceName": CHIRPSTACK_DEVICE_NAME,
                "devEui": CHIRPSTACK_DEV_EUI,
            },
            "object": {"data_sum": raw, UV_FIELD: -0.0058},
        },
        thingsboard={
            THINGSBOARD_FIELD: [{"ts": timestamp_ms, "value": -0.0058}],
            "data_data_sum": [{"ts": timestamp_ms, "value": raw}],
            "f_cnt": [{"ts": timestamp_ms, "value": 76278}],
        },
        influx_http_status=401,
    )

    assert report["result"] == "codec-and-thingsboard-current-influx-blocked-by-shared-token"
    assert report["influxdb"]["expected_measurement"] == INFLUX_MEASUREMENT
    assert report["checks"]["thingsboard_uv_matches"] is True
