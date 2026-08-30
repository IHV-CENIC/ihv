"""Coverage for the read-only EM300-DI delivery audit and field-recovery boundary."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

from dashboard.chirpstack import em300_di_audit_chirpstack as chirpstack_audit
from dashboard.chirpstack.client import ChirpStackSettings
from dashboard.chirpstack.em300_di_audit_contract import build_report
from tests.chirpstack_reconciliation_test_support import assert_no_nested_keys


def test_em300_reader_reuses_shared_client_resource_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Do not reconstruct services or requests already owned by the shared client."""

    channel = object()
    profiles = object()
    shared_client = SimpleNamespace(
        channel=channel,
    )
    client_factory = Mock(return_value=shared_client)
    profile_stub = Mock(return_value=profiles)
    monkeypatch.setattr(chirpstack_audit, "ChirpStackClient", client_factory)
    monkeypatch.setattr(
        chirpstack_audit.device_profile_pb2_grpc,
        "DeviceProfileServiceStub",
        profile_stub,
    )
    settings = ChirpStackSettings("http://chirpstack:8080", "key", "tenant")

    reader = chirpstack_audit.ChirpStackEm300Reader(settings)

    assert reader.profiles is profiles
    assert not hasattr(reader, "applications")
    assert not hasattr(reader, "tenants")
    assert not hasattr(reader, "_application_items")
    source = Path(chirpstack_audit.__file__).read_text(encoding="utf-8")
    assert "self.client.application_items()" in source
    assert "ListApplicationsRequest" not in source
    assert "self.client.integration_items(" in source
    assert "ListIntegrationsRequest" not in source
    assert "self.client.device_items(" in source
    assert "ListDevicesRequest" not in source
    assert source.count("self.client.get_device(") == 2
    assert "GetDeviceRequest" not in source
    assert "self.client.tenant()" in source
    assert "GetTenantRequest" not in source
    client_factory.assert_called_once_with(settings)
    profile_stub.assert_called_once_with(channel)


def _chirpstack_state() -> dict[str, Any]:
    """Return the minimum server-ready state consumed by the report builder."""

    return {
        "application_id": "configured-application",
        "is_disabled": False,
        "device_profile": {"supports_otaa": True},
        "otaa_keys_configured": True,
        "thingsboard_access_token_configured": True,
        "thingsboard_access_token_collision_devices": [],
        "queue_count": 0,
        "integrations": ["INFLUX_DB", "MQTT_GLOBAL", "THINGS_BOARD"],
    }


def _thingsboard_state(latest_uplink_at: str) -> dict[str, Any]:
    """Return downstream evidence newer than the migrated server's last-seen field."""

    return {
        "application_id": "configured-application",
        "latest_uplink_at": latest_uplink_at,
        "post_chirpstack_last_seen_frame_counter_rows": {"count": 10},
    }


def test_build_report_requires_field_work_after_a_full_silent_day() -> None:
    """Do not pretend a Class A device can be remotely woken without an uplink."""

    report = build_report(
        chirpstack=_chirpstack_state(),
        thingsboard=_thingsboard_state("2026-08-01T00:00:00.000Z"),
        influxdb={"configured_token_probe_http_status": 401},
        recorded_at="2026-08-03T00:00:00Z",
    )

    assert report["diagnosis"] == {
        "result": "field-intervention-required",
        "server_contract_ready": True,
        "silent_hours": 48.0,
        "class_a_downlink_requires_device_uplink": True,
        "downlink_queued": False,
        "server_mutations": 0,
        "thingsboard_integration_issue": False,
        "influxdb_issue": "fleet-wide-invalid-shared-token",
        "active_source_matches_configured_chirpstack": True,
        "chirpstack_last_seen_is_not_authoritative_for_outage_start": True,
    }
    assert report["field_recovery"]["factory_reset"] == "do-not-use"


def test_build_report_keeps_recent_silence_in_monitoring_state() -> None:
    """Avoid escalating a device that has not yet missed a full day."""

    report = build_report(
        chirpstack=_chirpstack_state(),
        thingsboard=_thingsboard_state("2026-08-03T18:00:00.000Z"),
        influxdb={"configured_token_probe_http_status": 204},
        recorded_at="2026-08-04T00:00:00Z",
    )

    assert report["diagnosis"]["result"] == "monitor-before-field-intervention"
    assert report["diagnosis"]["influxdb_issue"] == "none-observed"


def test_build_report_isolates_an_alternate_active_chirpstack_source() -> None:
    """Do not clear Influx delivery while active uplinks bypass its application."""

    thingsboard = _thingsboard_state("2026-08-03T23:50:00.000Z")
    thingsboard["application_id"] = "alternate-application"
    report = build_report(
        chirpstack=_chirpstack_state(),
        thingsboard=thingsboard,
        influxdb={"configured_token_probe_http_status": 204},
        recorded_at="2026-08-04T00:00:00Z",
    )

    assert report["diagnosis"]["result"] == (
        "alternate-chirpstack-source-requires-reconciliation"
    )
    assert report["diagnosis"]["active_source_matches_configured_chirpstack"] is False
    assert report["diagnosis"]["influxdb_issue"] == (
        "active-source-bypasses-verified-integration"
    )
    assert report["diagnosis"]["server_contract_ready"] is True
    assert report["diagnosis"]["server_mutations"] == 0


def test_live_audit_artifact_preserves_the_redacted_delivery_boundary() -> None:
    """Keep the current live finding explicit without retaining any credential material."""

    report = json.loads(
        Path("dashboard/chirpstack/reconciliation/em300-di-audit.json").read_text(
            encoding="utf-8"
        )
    )

    assert report["schema_version"] == 1
    assert report["device"] == {
        "name": "EM300-DI",
        "dev_eui": "24e124136f206762",
    }
    assert report["chirpstack"]["application_id"] == ("384349c9-7ae9-4520-90d6-8332c7fe0dd9")
    assert report["chirpstack"]["tenant"] == {
        "id": "68523723-483d-484e-a36b-8ae3ddc3fcd3",
        "name": "Iron Horse Vineyards",
    }
    assert report["chirpstack"]["last_seen_at"] == "2025-12-20T00:44:32.020145Z"
    assert report["chirpstack"]["device_profile"]["uplink_interval_seconds"] == 600
    assert report["thingsboard"]["application_id"] == ("2f81b6fd-c77d-433b-b33f-27abbd28effc")
    latest_uplink_at = report["thingsboard"]["latest_uplink_at"]
    retained_rows = report["thingsboard"]["post_chirpstack_last_seen_frame_counter_rows"]
    assert latest_uplink_at >= "2026-08-09T16:24:51.954Z"
    assert retained_rows["count"] >= 5989
    assert retained_rows["first_at"] == "2025-12-20T00:44:32.089Z"
    assert retained_rows["last_at"] == latest_uplink_at
    assert report["thingsboard"]["latest_uplink"]["f_cnt"] >= 17
    assert report["diagnosis"]["result"] == (
        "alternate-chirpstack-source-requires-reconciliation"
    )
    assert report["diagnosis"]["active_source_matches_configured_chirpstack"] is False
    assert report["diagnosis"]["influxdb_issue"] == (
        "active-source-bypasses-verified-integration"
    )
    assert report["diagnosis"]["server_mutations"] == 0
    assert report["influxdb"]["configured_token_probe_http_status"] == 204
    assert report["influxdb"]["token_in_report"] is False

    assert_no_nested_keys(report, {"token", "app_key", "nwk_key", "dev_addr"})
