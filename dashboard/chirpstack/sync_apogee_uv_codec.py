#!/usr/bin/env python3
"""Guard and deploy the Apogee SU-221 ChirpStack payload decoder."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

import grpc
from chirpstack_api.api import (
    application_pb2,
    application_pb2_grpc,
    device_pb2,
    device_pb2_grpc,
    device_profile_pb2,
    device_profile_pb2_grpc,
)
from google.protobuf.json_format import MessageToDict

from dashboard.chirpstack.client import ChirpStackSettings, load_settings
from scripts.json_helpers import write_json


PROFILE_NAME = "SDI-12-LS-Apogee"
DEVICE_NAME = "SDI-12-LS-US915-6"
DEV_EUI = "a8404117585fd05d"
UV_FIELD = "uv_a_irradiance_w_m2"
LEGACY_FIELD_ASSIGNMENT = "decode.uv_irradiance ="
LEGACY_START = "        // --- APOGEE SU-221 CUSTOM INLINE FILTER START ---\n"
NODE_TYPE_ANCHOR = '        decode.Node_type="SDI12-LS"; \n'
CORRECTED_BLOCK = """        // --- APOGEE SU-221 W/M2 DECODER START ---
        // Dragino prefixes the SDI-12 response with control bytes. Reuse the
        // factory filter to preserve the one-character address and response.
        var rawStr = "";
        for (var k = 3; k < bytes.length; k++) {
            if (bytes[k] >= 0xF0) {
                k = k + 1;
            }
            else if ((bytes[k] == 0x0D) || (bytes[k] == 0x0A) ||
                     ((bytes[k] >= 0x20) && (bytes[k] <= 0x7E))) {
                rawStr += String.fromCharCode(bytes[k]);
            }
        }
        decode.data_sum = rawStr;

        // SU-221 M/M0 returns W/m2. The first character is the SDI-12 address.
        var uvValue = parseFloat(rawStr.substring(1));
        if (!isNaN(uvValue)) {
            decode.uv_a_irradiance_w_m2 = uvValue;
        }
        // --- APOGEE SU-221 W/M2 DECODER END ---

"""

SAMPLE_PAYLOADS = {
    "negative": bytes.fromhex("0d6201f11130092d302e303230322035370d3849660d0a"),
    "positive": bytes.fromhex("0d6201f1113009302e303038372035370d3827570d0a"),
}
EXPECTED_UV_VALUES = {"negative": -0.0202, "positive": 0.0087}


def _utc_now() -> str:
    """Return the current UTC time in stable report form."""

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def patch_codec_script(script: str) -> str:
    """Replace the deployed offset-dependent Apogee branch exactly once."""

    canonical_assignment = f"decode.{UV_FIELD} ="
    if canonical_assignment in script:
        if script.count(canonical_assignment) != 1:
            raise ValueError("Canonical Apogee UV assignment is ambiguous")
        if LEGACY_FIELD_ASSIGNMENT in script:
            raise ValueError("Canonical and legacy Apogee UV assignments coexist")
        return script
    if script.count(LEGACY_START) != 1:
        raise ValueError("Legacy Apogee decoder start is missing or ambiguous")
    if script.count(NODE_TYPE_ANCHOR) != 1:
        raise ValueError("Apogee decoder end anchor is missing or ambiguous")
    start = script.index(LEGACY_START)
    end = script.index(NODE_TYPE_ANCHOR, start)
    return script[:start] + CORRECTED_BLOCK + script[end:]


def decode_payload(script: str, *, payload: bytes, f_port: int = 2) -> dict[str, Any]:
    """Execute one ChirpStack JavaScript decoder against a real payload."""

    runner = """
const vm = require('node:vm');
const input = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const sandbox = {};
vm.runInNewContext(input.script, sandbox);
if (typeof sandbox.decodeUplink !== 'function') throw new Error('decodeUplink missing');
const bytes = Array.from(Buffer.from(input.payload, 'hex'));
const output = sandbox.decodeUplink({bytes, fPort: input.fPort, variables: {}});
process.stdout.write(JSON.stringify(output));
"""
    completed = subprocess.run(
        ["node", "-e", runner],
        input=json.dumps({"script": script, "payload": payload.hex(), "fPort": f_port}),
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode:
        raise ValueError(f"JavaScript decode failed: {completed.stderr.strip()}")
    output = json.loads(completed.stdout)
    if not isinstance(output, dict):
        raise ValueError("JavaScript decoder returned a non-object result")
    return output


def validate_codec(script: str) -> dict[str, dict[str, Any]]:
    """Prove the canonical field on retained positive and negative uplinks."""

    outputs: dict[str, dict[str, Any]] = {}
    for label, payload in SAMPLE_PAYLOADS.items():
        output = decode_payload(script, payload=payload)
        data = output.get("data")
        if not isinstance(data, dict):
            raise ValueError(f"{label} sample did not return a data object")
        if data.get(UV_FIELD) != EXPECTED_UV_VALUES[label]:
            raise ValueError(f"{label} sample did not decode the expected UV-A value")
        if not isinstance(data.get("data_sum"), str):
            raise ValueError(f"{label} sample did not preserve the raw SDI-12 response")
        outputs[label] = data
    return outputs


class ApogeeCodecManager:
    """Own exact Apogee profile discovery, mutation, and readback."""

    def __init__(self, settings: ChirpStackSettings) -> None:
        self.settings = settings
        self.channel = grpc.insecure_channel(settings.endpoint)
        self.applications = application_pb2_grpc.ApplicationServiceStub(self.channel)
        self.devices = device_pb2_grpc.DeviceServiceStub(self.channel)
        self.profiles = device_profile_pb2_grpc.DeviceProfileServiceStub(self.channel)

    def profile_response(self) -> device_profile_pb2.GetDeviceProfileResponse:
        """Return the one exact Apogee profile and its timestamps."""

        listed = self.profiles.List(
            device_profile_pb2.ListDeviceProfilesRequest(
                limit=100,
                tenant_id=self.settings.tenant_id,
                search=PROFILE_NAME,
            ),
            metadata=self.settings.metadata,
            timeout=20,
        )
        matches = [item for item in listed.result if item.name == PROFILE_NAME]
        if len(matches) != 1:
            raise ValueError(f"Expected one {PROFILE_NAME} profile, found {len(matches)}")
        return self.profiles.Get(
            device_profile_pb2.GetDeviceProfileRequest(id=matches[0].id),
            metadata=self.settings.metadata,
            timeout=20,
        )

    def assigned_devices(self, profile_id: str) -> list[dict[str, str]]:
        """Return every device assigned to the specified profile."""

        applications = self.applications.List(
            application_pb2.ListApplicationsRequest(
                limit=100,
                tenant_id=self.settings.tenant_id,
            ),
            metadata=self.settings.metadata,
            timeout=20,
        )
        assigned: list[dict[str, str]] = []
        for application in applications.result:
            devices = self.devices.List(
                device_pb2.ListDevicesRequest(limit=100, application_id=application.id),
                metadata=self.settings.metadata,
                timeout=20,
            )
            for device in devices.result:
                if device.device_profile_id == profile_id:
                    assigned.append(
                        {
                            "application_name": application.name,
                            "device_name": device.name,
                            "dev_eui": device.dev_eui,
                        }
                    )
        return sorted(assigned, key=lambda item: item["dev_eui"])

    def queue_count(self) -> int:
        """Return the Apogee node's pending downlink count."""

        return self.devices.GetQueue(
            device_pb2.GetDeviceQueueItemsRequest(dev_eui=DEV_EUI, count_only=True),
            metadata=self.settings.metadata,
            timeout=20,
        ).total_count

    def update_profile(self, profile: device_profile_pb2.DeviceProfile) -> None:
        """Replace the complete profile while preserving every non-codec field."""

        self.profiles.Update(
            device_profile_pb2.UpdateDeviceProfileRequest(device_profile=profile),
            metadata=self.settings.metadata,
            timeout=20,
        )


def _require_exact_assignment(assigned: list[dict[str, str]]) -> None:
    """Reject a profile mutation that could affect an unexpected device."""

    expected = [
        {
            "application_name": "SDI-12-LS",
            "device_name": DEVICE_NAME,
            "dev_eui": DEV_EUI,
        }
    ]
    if assigned != expected:
        raise ValueError(f"Unexpected devices use {PROFILE_NAME}: {assigned}")


def prepare_codec(
    manager: ApogeeCodecManager,
    *,
    apply: bool,
    snapshot: Path | None = None,
) -> dict[str, Any]:
    """Validate and optionally deploy the isolated Apogee codec correction."""

    response = manager.profile_response()
    original = response.device_profile
    assigned = manager.assigned_devices(original.id)
    _require_exact_assignment(assigned)
    if manager.queue_count() != 0:
        raise ValueError("Apogee downlink queue must be empty before profile mutation")

    patched_script = patch_codec_script(original.payload_codec_script)
    outputs = validate_codec(patched_script)
    already_current = patched_script == original.payload_codec_script
    report: dict[str, Any] = {
        "schema_version": 1,
        "operation": "synchronize-apogee-su221-uv-codec",
        "recorded_at": _utc_now(),
        "apply": apply,
        "profile": {
            "id": original.id,
            "name": original.name,
            "created_at": response.created_at.ToJsonString(),
            "updated_at_before": response.updated_at.ToJsonString(),
            "payload_codec_runtime": device_profile_pb2.CodecRuntime.Name(
                original.payload_codec_runtime
            ),
        },
        "assigned_devices": assigned,
        "downlink_queue_count": 0,
        "field": {"name": UV_FIELD, "quantity": "UV-A irradiance", "unit": "W/m2"},
        "sample_outputs": outputs,
        "original_sha256": hashlib.sha256(
            original.payload_codec_script.encode("utf-8")
        ).hexdigest(),
        "patched_sha256": hashlib.sha256(patched_script.encode("utf-8")).hexdigest(),
        "already_current": already_current,
        "updated": False,
    }
    if not apply or already_current:
        return report
    if snapshot is None:
        raise ValueError("A snapshot path is required for live profile mutation")
    if snapshot.exists():
        raise ValueError(f"Refusing to overwrite existing snapshot: {snapshot}")
    write_json(
        snapshot,
        {
            "schema_version": 1,
            "recorded_at": report["recorded_at"],
            "device_profile": MessageToDict(
                original,
                preserving_proto_field_name=True,
            ),
        },
        create_parents=True,
        sort_keys=True,
    )

    updated = device_profile_pb2.DeviceProfile()
    updated.CopyFrom(original)
    updated.payload_codec_script = patched_script
    try:
        manager.update_profile(updated)
        persisted = manager.profile_response()
        if persisted.device_profile.payload_codec_script != patched_script:
            raise ValueError("Patched Apogee codec did not persist exactly")
    except (grpc.RpcError, ValueError):
        manager.update_profile(original)
        raise
    report["updated"] = True
    report["profile"]["updated_at_after"] = persisted.updated_at.ToJsonString()
    return report


def main() -> int:
    """Dry-run by default and require durable rollback/report paths on apply."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.apply and (args.snapshot is None or args.report is None):
        parser.error("--snapshot and --report are required with --apply")
    try:
        report = prepare_codec(
            ApogeeCodecManager(load_settings(args.env_file)),
            apply=args.apply,
            snapshot=args.snapshot,
        )
    except (grpc.RpcError, OSError, ValueError) as error:
        print(f"Apogee UV codec synchronization failed: {error}", file=sys.stderr)
        return 1
    if args.report is not None:
        write_json(args.report, report, create_parents=True, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "DEV_EUI",
    "DEVICE_NAME",
    "PROFILE_NAME",
    "UV_FIELD",
    "ApogeeCodecManager",
    "decode_payload",
    "patch_codec_script",
    "prepare_codec",
    "validate_codec",
]
