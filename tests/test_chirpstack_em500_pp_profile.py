"""Tests for the canonical EM500-PP profile identity and decoder contract."""

from __future__ import annotations

import json
from pathlib import Path

from dashboard.chirpstack.milesight_profile_decoder import (
    execute_decoder,
    load_pinned_decoder,
)
from dashboard.chirpstack.sync_em500_pp_profile import (
    PROFILE_CONTRACT,
    validate_decoder,
)


def test_pinned_official_decoder_matches_hash_and_samples() -> None:
    """Lock the repo copy to Milesight's reviewed source and payload contract."""

    script = load_pinned_decoder(PROFILE_CONTRACT)
    outputs = validate_decoder(script)

    assert outputs["milesight_readme"] == {"battery": 100, "pressure": 10}
    assert outputs["current_pressure"] == {"pressure": 216}
    assert outputs["history"] == {"history": [{"timestamp": 1666938125, "pressure": 10}]}
    assert outputs["metadata"] == {
        "ipso_version": "v1.0",
        "hardware_version": "v3.1",
        "firmware_version": "v3.1",
        "lorawan_class": "Class A",
    }
    assert outputs["reset_status"] == {
        "reset_event": "reset",
        "device_status": "on",
    }


def test_live_rollout_preserves_exact_isolated_profile_evidence() -> None:
    """Keep the reviewed live mutation and rollback boundary durable."""

    report = json.loads(
        Path("dashboard/chirpstack/reconciliation/em500-pp-profile-rollout.json").read_text(
            encoding="utf-8"
        )
    )
    snapshot = json.loads(
        Path("dashboard/chirpstack/reconciliation/em500-pp-profile-before.json").read_text(
            encoding="utf-8"
        )
    )

    assert report["operation"] == PROFILE_CONTRACT.operation
    assert report["apply"] is True
    assert report["updated"] is True
    assert report["downlink_queue_count"] == 0
    assert report["assigned_devices"] == PROFILE_CONTRACT.expected_assignment()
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


def test_live_runtime_proves_no_historical_redecode_is_required() -> None:
    """Keep the no-backfill decision tied to exact retained payload equivalence."""

    snapshot = json.loads(
        Path("dashboard/chirpstack/reconciliation/em500-pp-profile-before.json").read_text(
            encoding="utf-8"
        )
    )
    audit = json.loads(
        Path("dashboard/chirpstack/reconciliation/em500-pp-runtime-audit.json").read_text(
            encoding="utf-8"
        )
    )
    legacy_script = snapshot["device_profile"]["payload_codec_script"]
    current_script = load_pinned_decoder(PROFILE_CONTRACT)

    for payload_hex, evidence in audit["retained_chirpstack_window"]["payload_shapes"].items():
        payload = bytes.fromhex(payload_hex)
        assert execute_decoder(
            legacy_script,
            payload,
            device_label=PROFILE_CONTRACT.device_label,
        ) == execute_decoder(
            current_script,
            payload,
            device_label=PROFILE_CONTRACT.device_label,
        )
        assert evidence["legacy_and_current_match"] is True

    assert audit["historical_redecode"]["required"] is False
    assert audit["historical_redecode"]["writes_applied"] is False
    assert audit["checks"] == {
        "first_post_update_uplink": True,
        "influxdb_frame_counter_matches": True,
        "influxdb_pressure_matches": True,
        "legacy_and_current_outputs_match_for_retained_payloads": True,
        "retained_payloads_use_existing_measurement_channels_only": True,
        "thingsboard_frame_counter_matches": True,
        "thingsboard_pressure_matches": True,
    }
    assert audit["post_update_uplink"]["chirpstack"]["f_cnt"] == 4626
    assert audit["thingsboard"]["f_cnt"] == 4626
    assert audit["influxdb"]["f_cnt"] == 4626
