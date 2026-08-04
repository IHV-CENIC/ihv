"""Coverage for the read-only EM300-DI delivery audit and field-recovery boundary."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from dashboard.chirpstack.em300_di_audit_contract import build_report


def _chirpstack_state() -> dict[str, Any]:
    """Return the minimum server-ready state consumed by the report builder."""

    return {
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
    assert report["chirpstack"]["last_seen_at"] == "2025-12-20T00:44:32.020145Z"
    assert report["thingsboard"]["latest_uplink_at"] == "2026-07-31T18:36:15.588Z"
    assert report["thingsboard"]["post_chirpstack_last_seen_frame_counter_rows"] == {
        "count": 5770,
        "first_at": "2025-12-20T00:44:32.089Z",
        "last_at": "2026-07-31T18:36:15.588Z",
    }
    assert report["thingsboard"]["latest_uplink"]["f_cnt"] == 117
    assert report["diagnosis"]["result"] == "field-intervention-required"
    assert report["diagnosis"]["server_mutations"] == 0
    assert report["influxdb"]["configured_token_probe_http_status"] == 401
    assert report["influxdb"]["token_in_report"] is False

    def all_keys(value: object) -> set[str]:
        if isinstance(value, dict):
            return set(value) | {key for item in value.values() for key in all_keys(item)}
        if isinstance(value, list):
            return {key for item in value for key in all_keys(item)}
        return set()

    assert all_keys(report).isdisjoint({"token", "app_key", "nwk_key", "dev_addr"})
