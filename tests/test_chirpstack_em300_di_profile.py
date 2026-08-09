"""Tests for the guarded canonical EM300-DI profile synchronization."""

from __future__ import annotations

import json
from pathlib import Path

from chirpstack_api.api import device_profile_pb2

from dashboard.chirpstack.em300_di_audit_contract import DEVICE_NAME, DEV_EUI
from dashboard.chirpstack.sync_em300_di_profile import (
    OFFICIAL_DECODER_SHA256,
    PROFILE_NAME,
    UPLINK_INTERVAL_SECONDS,
    load_official_decoder,
    prepare_profile,
    validate_decoder,
)


LEGACY_SCRIPT = "function decodeUplink(input) { return {data: {}}; }\n"


def _profile_response(
    script: str = LEGACY_SCRIPT,
    *,
    interval: int = 3600,
) -> device_profile_pb2.GetDeviceProfileResponse:
    response = device_profile_pb2.GetDeviceProfileResponse()
    response.device_profile.id = "em300-profile-id"
    response.device_profile.name = PROFILE_NAME
    response.device_profile.payload_codec_runtime = device_profile_pb2.JS
    response.device_profile.payload_codec_script = script
    response.device_profile.uplink_interval = interval
    response.created_at.FromJsonString("2026-02-21T13:00:00Z")
    response.updated_at.FromJsonString("2026-02-21T13:00:00Z")
    return response


class _FakeManager:
    """Retain complete profile updates for dry-run and apply tests."""

    def __init__(self, *, script: str = LEGACY_SCRIPT, interval: int = 3600) -> None:
        self.response = _profile_response(script, interval=interval)
        self.updates: list[device_profile_pb2.DeviceProfile] = []
        self.queue_items = 0
        self.assignment = [
            {
                "application_name": "EM300-DI",
                "device_name": DEVICE_NAME,
                "dev_eui": DEV_EUI,
            }
        ]

    def profile_response(self) -> device_profile_pb2.GetDeviceProfileResponse:
        return self.response

    def tenant_identity(self) -> dict[str, str]:
        return {
            "id": "68523723-483d-484e-a36b-8ae3ddc3fcd3",
            "name": "Iron Horse Vineyards",
        }

    def assigned_devices(self, profile_id: str) -> list[dict[str, str]]:
        assert profile_id == "em300-profile-id"
        return self.assignment

    def queue_count(self) -> int:
        return self.queue_items

    def update_profile(self, profile: device_profile_pb2.DeviceProfile) -> None:
        persisted = device_profile_pb2.DeviceProfile()
        persisted.CopyFrom(profile)
        self.updates.append(persisted)
        self.response.device_profile.CopyFrom(persisted)
        self.response.updated_at.FromJsonString("2026-08-09T17:00:00Z")


def test_pinned_official_decoder_matches_hash_and_samples() -> None:
    """Lock the repo copy to Milesight's reviewed source and payload contract."""

    script = load_official_decoder()
    outputs = validate_decoder(script)

    assert outputs["milesight_readme"]["history"] == [
        {
            "timestamp": 1665561758,
            "temperature": 27.2,
            "humidity": 46.5,
            "gpio_type": "counter",
            "pulse": 256,
        }
    ]
    assert outputs["current_conversion"] == {
        "battery": 76,
        "temperature": 20.7,
        "humidity": 48,
        "water_conv": 1,
        "pulse_conv": 1,
        "water": 1,
    }
    assert outputs["reset_status"] == {
        "reset_event": "reset",
        "device_status": "on",
    }


def test_decoder_loader_rejects_unreviewed_content(tmp_path: Path) -> None:
    """Do not silently deploy a changed upstream decoder."""

    candidate = tmp_path / "em300.js"
    candidate.write_text("function decodeUplink() {}\n", encoding="utf-8")

    try:
        load_official_decoder(candidate)
    except ValueError as error:
        assert str(error).startswith("Unexpected EM300-DI decoder SHA-256:")
    else:
        raise AssertionError("unreviewed decoder content was accepted")


def test_prepare_profile_dry_run_detects_codec_and_interval_drift() -> None:
    """Report both discrepancies without changing the live profile by default."""

    manager = _FakeManager()
    report = prepare_profile(manager, apply=False)

    assert report["official_sha256"] == OFFICIAL_DECODER_SHA256
    assert report["tenant"]["name"] == "Iron Horse Vineyards"
    assert report["codec_already_current"] is False
    assert report["interval_already_current"] is False
    assert report["profile"]["uplink_interval_before_seconds"] == 3600
    assert report["profile"]["uplink_interval_after_seconds"] == 600
    assert report["updated"] is False
    assert manager.updates == []


def test_prepare_profile_snapshots_then_applies_exact_contract(tmp_path: Path) -> None:
    """Preserve rollback state before synchronizing codec and cadence metadata."""

    manager = _FakeManager()
    snapshot = tmp_path / "em300-before.json"
    report = prepare_profile(manager, apply=True, snapshot=snapshot)

    assert report["updated"] is True
    assert len(manager.updates) == 1
    assert manager.updates[0].payload_codec_script == load_official_decoder()
    assert manager.updates[0].uplink_interval == UPLINK_INTERVAL_SECONDS
    saved = json.loads(snapshot.read_text(encoding="utf-8"))
    assert saved["device_profile"]["payload_codec_script"] == LEGACY_SCRIPT
    assert saved["device_profile"]["uplink_interval"] == 3600


def test_prepare_profile_rejects_shared_profile_or_pending_downlink() -> None:
    """Keep the mutation isolated and avoid changing a profile during queue work."""

    manager = _FakeManager()
    manager.assignment.append(
        {
            "application_name": "other",
            "device_name": "other",
            "dev_eui": "0000000000000000",
        }
    )
    try:
        prepare_profile(manager, apply=False)
    except ValueError as error:
        assert str(error).startswith("Unexpected devices use EM300-DI:")
    else:
        raise AssertionError("shared profile was accepted")

    manager = _FakeManager()
    manager.queue_items = 1
    try:
        prepare_profile(manager, apply=False)
    except ValueError as error:
        assert str(error) == ("EM300-DI downlink queue must be empty before profile mutation")
    else:
        raise AssertionError("profile with pending downlink was accepted")


def test_live_rollout_preserves_exact_isolated_profile_evidence() -> None:
    """Keep the reviewed live mutation and rollback boundary durable."""

    report = json.loads(
        Path("dashboard/chirpstack/reconciliation/em300-di-profile-rollout.json").read_text(
            encoding="utf-8"
        )
    )
    snapshot = json.loads(
        Path("dashboard/chirpstack/reconciliation/em300-di-profile-before.json").read_text(
            encoding="utf-8"
        )
    )

    assert report["operation"] == "synchronize-em300-di-profile"
    assert report["apply"] is True
    assert report["updated"] is True
    assert report["downlink_queue_count"] == 0
    assert report["assigned_devices"] == [
        {
            "application_name": "EM300-DI",
            "device_name": DEVICE_NAME,
            "dev_eui": DEV_EUI,
        }
    ]
    assert report["tenant"] == {
        "id": "68523723-483d-484e-a36b-8ae3ddc3fcd3",
        "name": "Iron Horse Vineyards",
    }
    assert report["official_source"]["sha256"] == OFFICIAL_DECODER_SHA256
    assert report["profile"]["uplink_interval_before_seconds"] == 3600
    assert report["profile"]["uplink_interval_after_seconds"] == 600
    assert snapshot["device_profile"]["id"] == report["profile"]["id"]
    assert snapshot["device_profile"]["uplink_interval"] == 3600

    def all_keys(value: object) -> set[str]:
        if isinstance(value, dict):
            return set(value) | {key for item in value.values() for key in all_keys(item)}
        if isinstance(value, list):
            return {key for item in value for key in all_keys(item)}
        return set()

    assert all_keys(report).isdisjoint({"token", "app_key", "nwk_key"})
    assert all_keys(snapshot).isdisjoint({"token", "app_key", "nwk_key"})
