"""Tests for the isolated Apogee SU-221 ChirpStack codec correction."""

from __future__ import annotations

import json
from pathlib import Path

from chirpstack_api.api import device_profile_pb2

from dashboard.chirpstack.audit_apogee_uv import (
    INFLUX_MEASUREMENT,
    THINGSBOARD_FIELD,
    correlate_runtime,
)
from dashboard.chirpstack.sync_apogee_uv_codec import (
    DEV_EUI,
    DEVICE_NAME,
    PROFILE_NAME,
    UV_FIELD,
    decode_payload,
    patch_codec_script,
    prepare_codec,
    validate_codec,
)


LEGACY_SCRIPT = """function decodeUplink(input) {
    return { data: Decode(input.fPort, input.bytes, input.variables) };
}

function Decode(fPort, bytes, variables) {
        var decode={};
        // --- APOGEE SU-221 CUSTOM INLINE FILTER START ---
        decode.uv_irradiance = 0.0;
        decode.Node_type="SDI12-LS"; 
        return decode;
}
"""


def _profile_response(script: str) -> device_profile_pb2.GetDeviceProfileResponse:
    response = device_profile_pb2.GetDeviceProfileResponse()
    response.device_profile.id = "apogee-profile-id"
    response.device_profile.name = PROFILE_NAME
    response.device_profile.payload_codec_runtime = device_profile_pb2.JS
    response.device_profile.payload_codec_script = script
    response.created_at.FromJsonString("2026-05-29T05:20:46Z")
    response.updated_at.FromJsonString("2026-05-29T05:20:46Z")
    return response


class _FakeManager:
    """Retain complete profile updates for dry-run and apply tests."""

    def __init__(self, script: str) -> None:
        self.response = _profile_response(script)
        self.updates: list[device_profile_pb2.DeviceProfile] = []

    def profile_response(self) -> device_profile_pb2.GetDeviceProfileResponse:
        return self.response

    def assigned_devices(self, profile_id: str) -> list[dict[str, str]]:
        assert profile_id == "apogee-profile-id"
        return [
            {
                "application_name": "SDI-12-LS",
                "device_name": DEVICE_NAME,
                "dev_eui": DEV_EUI,
            }
        ]

    def queue_count(self) -> int:
        return 0

    def update_profile(self, profile: device_profile_pb2.DeviceProfile) -> None:
        persisted = device_profile_pb2.DeviceProfile()
        persisted.CopyFrom(profile)
        self.updates.append(persisted)
        self.response.device_profile.CopyFrom(persisted)
        self.response.updated_at.FromJsonString("2026-08-04T06:40:00Z")


def test_patch_decodes_retained_positive_and_negative_uplinks() -> None:
    patched = patch_codec_script(LEGACY_SCRIPT)

    outputs = validate_codec(patched)

    assert outputs["negative"][UV_FIELD] == -0.0202
    assert outputs["positive"][UV_FIELD] == 0.0087
    assert outputs["negative"]["data_sum"] == "0-0.0202 57\r8If\r\n"
    assert "decode.uv_irradiance =" not in patched
    assert patch_codec_script(patched) == patched


def test_patch_omits_canonical_field_when_payload_has_no_measurement() -> None:
    output = decode_payload(patch_codec_script(LEGACY_SCRIPT), payload=b"\x0d\x62\x01")

    assert UV_FIELD not in output["data"]
    assert output["data"]["data_sum"] == ""


def test_patch_rejects_missing_live_profile_anchor() -> None:
    try:
        patch_codec_script("function decodeUplink(input) { return {data: {}}; }")
    except ValueError as error:
        assert str(error) == "Legacy Apogee decoder start is missing or ambiguous"
    else:
        raise AssertionError("missing legacy anchor was accepted")


def test_prepare_codec_dry_run_does_not_mutate_profile() -> None:
    manager = _FakeManager(LEGACY_SCRIPT)

    report = prepare_codec(manager, apply=False)

    assert report["already_current"] is False
    assert report["updated"] is False
    assert report["downlink_queue_count"] == 0
    assert manager.updates == []


def test_prepare_codec_snapshots_then_applies_exact_profile(tmp_path: Path) -> None:
    manager = _FakeManager(LEGACY_SCRIPT)
    snapshot = tmp_path / "apogee-before.json"

    report = prepare_codec(manager, apply=True, snapshot=snapshot)

    assert report["updated"] is True
    assert len(manager.updates) == 1
    assert f"decode.{UV_FIELD} =" in manager.updates[0].payload_codec_script
    saved = json.loads(snapshot.read_text(encoding="utf-8"))
    assert saved["device_profile"]["payload_codec_script"] == LEGACY_SCRIPT


def test_runtime_correlation_proves_thingsboard_and_reports_influx_block() -> None:
    timestamp = "2026-08-04T06:44:50.123456789+00:00"
    timestamp_ms = 1_785_825_890_187
    raw = "0-0.0058 57\r8R6\r\n"
    report = correlate_runtime(
        chirpstack={
            "time": timestamp,
            "fCnt": 76278,
            "deviceInfo": {"deviceName": DEVICE_NAME},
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
