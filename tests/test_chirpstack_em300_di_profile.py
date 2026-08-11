"""Tests for the canonical EM300-DI profile identity and decoder contract."""

from __future__ import annotations

import json
from pathlib import Path

from dashboard.chirpstack.em300_di_audit_contract import DEVICE_NAME, DEV_EUI
from dashboard.chirpstack.milesight_profile_decoder import load_pinned_decoder
from dashboard.chirpstack.sync_em300_di_profile import (
    PROFILE_CONTRACT,
    validate_decoder,
)


def test_pinned_official_decoder_matches_hash_and_samples() -> None:
    """Lock the repo copy to Milesight's reviewed source and payload contract."""

    script = load_pinned_decoder(PROFILE_CONTRACT)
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

    assert report["operation"] == PROFILE_CONTRACT.operation
    assert report["apply"] is True
    assert report["updated"] is True
    assert report["downlink_queue_count"] == 0
    assert report["assigned_devices"] == [
        {
            "application_name": PROFILE_CONTRACT.application_name,
            "device_name": DEVICE_NAME,
            "dev_eui": DEV_EUI,
        }
    ]
    assert report["tenant"] == {
        "id": "68523723-483d-484e-a36b-8ae3ddc3fcd3",
        "name": "Iron Horse Vineyards",
    }
    assert report["official_source"]["sha256"] == PROFILE_CONTRACT.decoder_sha256
    assert report["profile"]["uplink_interval_before_seconds"] == 3600
    assert report["profile"]["uplink_interval_after_seconds"] == 600
    assert snapshot["device_profile"]["id"] == report["profile"]["id"]
    assert snapshot["device_profile"]["uplink_interval"] == 3600

    def all_keys(value: object) -> set[str]:
        """Collect nested mapping keys from credential-free rollout evidence."""

        if isinstance(value, dict):
            return set(value) | {key for item in value.values() for key in all_keys(item)}
        if isinstance(value, list):
            return {key for item in value for key in all_keys(item)}
        return set()

    assert all_keys(report).isdisjoint({"token", "app_key", "nwk_key"})
    assert all_keys(snapshot).isdisjoint({"token", "app_key", "nwk_key"})
