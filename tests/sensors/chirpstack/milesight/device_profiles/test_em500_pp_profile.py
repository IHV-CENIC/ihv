"""Tests for the canonical EM500-PP profile identity and decoder contract."""

from __future__ import annotations

import json
from pathlib import Path

from sensors.chirpstack.codec_runner import execute_decoder
from sensors.chirpstack.milesight.device_profiles.profile_contracts import load_pinned_decoder
from sensors.chirpstack.milesight.device_profiles.sync_em500_pp_profile import (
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


def test_live_runtime_proves_no_historical_redecode_is_required() -> None:
    """Keep the no-backfill decision tied to exact retained payload equivalence."""

    snapshot = json.loads(
        Path(
            "tests/fixtures/operational_evidence/sensors/chirpstack/evidence/em500-pp-profile-before.json"
        ).read_text(encoding="utf-8")
    )
    audit = json.loads(
        Path(
            "tests/fixtures/operational_evidence/sensors/chirpstack/evidence/em500-pp-runtime-audit.json"
        ).read_text(encoding="utf-8")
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
