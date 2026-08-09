#!/usr/bin/env python3
"""Synchronize the canonical EM500-PP profile with Milesight's decoder."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Protocol

import grpc
from chirpstack_api.api import (
    application_pb2,
    application_pb2_grpc,
    device_pb2,
    device_pb2_grpc,
    device_profile_pb2,
    device_profile_pb2_grpc,
    tenant_pb2,
    tenant_pb2_grpc,
)
from google.protobuf.json_format import MessageToDict

from dashboard.chirpstack.client import ChirpStackSettings, load_settings
from scripts.json_helpers import write_json


DEVICE_NAME = "EM500-PP-4842"
DEV_EUI = "24e124126e471477"
PROFILE_NAME = "EM500-PP-4842 - Pipe Pressure Sensor"
APPLICATION_NAME = DEVICE_NAME
UPLINK_INTERVAL_SECONDS = 600
OFFICIAL_DECODER_COMMIT = "e79c9d8b25ec66b6aad34c9240cfaa2ccd1353e3"
OFFICIAL_DECODER_SHA256 = "1a0c0cd8bd319bd88af20ab7af7dff7bfdd3fb9a85ef4aabee2e53513b1a32a8"
OFFICIAL_DECODER_PATH = Path(__file__).parent / "codecs" / "em500_pp_decoder.js"
SAMPLE_PAYLOADS = {
    "milesight_readme": bytes.fromhex("017564037b0a00"),
    "current_pressure": bytes.fromhex("037bd800"),
    "history": bytes.fromhex("20ce0d755b630a00"),
    "metadata": bytes.fromhex("ff0110ff090310ff0a0301ff0f00"),
    "reset_status": bytes.fromhex("fffe01ff0b01"),
}


class ProfileManager(Protocol):
    """Describe the profile operations used by the guarded synchronizer."""

    def profile_response(self) -> device_profile_pb2.GetDeviceProfileResponse: ...

    def tenant_identity(self) -> dict[str, str]: ...

    def assigned_devices(self, profile_id: str) -> list[dict[str, str]]: ...

    def queue_count(self) -> int: ...

    def update_profile(self, profile: device_profile_pb2.DeviceProfile) -> None: ...


def _utc_now() -> str:
    """Return the current UTC timestamp in report form."""

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def load_official_decoder(path: Path = OFFICIAL_DECODER_PATH) -> str:
    """Load the pinned Milesight decoder after verifying its exact content hash."""

    script = path.read_text(encoding="utf-8")
    digest = hashlib.sha256(script.encode("utf-8")).hexdigest()
    if digest != OFFICIAL_DECODER_SHA256:
        raise ValueError(f"Unexpected EM500-PP decoder SHA-256: {digest}")
    return script


def decode_payload(script: str, payload: bytes, *, f_port: int = 85) -> dict[str, Any]:
    """Execute a ChirpStack JavaScript decoder against one payload."""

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
    if not isinstance(output, dict) or not isinstance(output.get("data"), dict):
        raise ValueError("EM500-PP decoder did not return a data object")
    return output


def validate_decoder(script: str) -> dict[str, dict[str, Any]]:
    """Validate official, live, history, metadata, and status payload contracts."""

    outputs = {
        label: decode_payload(script, payload)["data"]
        for label, payload in SAMPLE_PAYLOADS.items()
    }
    if outputs["milesight_readme"] != {"battery": 100, "pressure": 10}:
        raise ValueError("Milesight README sample did not decode exactly")
    if outputs["current_pressure"] != {"pressure": 216}:
        raise ValueError("EM500-PP live pressure payload did not decode exactly")
    if outputs["history"] != {"history": [{"timestamp": 1666938125, "pressure": 10}]}:
        raise ValueError("EM500-PP historical sample did not decode exactly")
    if outputs["metadata"] != {
        "ipso_version": "v1.0",
        "hardware_version": "v3.1",
        "firmware_version": "v3.1",
        "lorawan_class": "Class A",
    }:
        raise ValueError("EM500-PP metadata sample did not decode exactly")
    if outputs["reset_status"] != {
        "reset_event": "reset",
        "device_status": "on",
    }:
        raise ValueError("EM500-PP reboot/status payload did not decode exactly")
    return outputs


class Em500PpProfileManager:
    """Own exact EM500-PP profile discovery, mutation, and readback."""

    def __init__(self, settings: ChirpStackSettings) -> None:
        self.settings = settings
        self.channel = grpc.insecure_channel(settings.endpoint)
        self.applications = application_pb2_grpc.ApplicationServiceStub(self.channel)
        self.devices = device_pb2_grpc.DeviceServiceStub(self.channel)
        self.profiles = device_profile_pb2_grpc.DeviceProfileServiceStub(self.channel)
        self.tenants = tenant_pb2_grpc.TenantServiceStub(self.channel)

    def tenant_identity(self) -> dict[str, str]:
        """Return the configured tenant's stable ID and display name."""

        tenant = self.tenants.Get(
            tenant_pb2.GetTenantRequest(id=self.settings.tenant_id),
            metadata=self.settings.metadata,
            timeout=20,
        ).tenant
        return {"id": tenant.id, "name": tenant.name}

    def profile_response(self) -> device_profile_pb2.GetDeviceProfileResponse:
        """Return the one exact EM500-PP profile and its timestamps."""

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
        """Return the EM500-PP node's pending downlink count."""

        return self.devices.GetQueue(
            device_pb2.GetDeviceQueueItemsRequest(dev_eui=DEV_EUI, count_only=True),
            metadata=self.settings.metadata,
            timeout=20,
        ).total_count

    def update_profile(self, profile: device_profile_pb2.DeviceProfile) -> None:
        """Replace the complete profile while preserving every unrelated field."""

        self.profiles.Update(
            device_profile_pb2.UpdateDeviceProfileRequest(device_profile=profile),
            metadata=self.settings.metadata,
            timeout=20,
        )


def _require_exact_assignment(assigned: list[dict[str, str]]) -> None:
    """Reject a profile mutation that could affect an unexpected device."""

    expected = [
        {
            "application_name": APPLICATION_NAME,
            "device_name": DEVICE_NAME,
            "dev_eui": DEV_EUI,
        }
    ]
    if assigned != expected:
        raise ValueError(f"Unexpected devices use {PROFILE_NAME}: {assigned}")


def prepare_profile(
    manager: ProfileManager,
    *,
    apply: bool,
    snapshot: Path | None = None,
) -> dict[str, Any]:
    """Validate and optionally synchronize the canonical EM500-PP profile."""

    response = manager.profile_response()
    original = response.device_profile
    assigned = manager.assigned_devices(original.id)
    _require_exact_assignment(assigned)
    if manager.queue_count() != 0:
        raise ValueError("EM500-PP downlink queue must be empty before profile mutation")
    official_script = load_official_decoder()
    sample_outputs = validate_decoder(official_script)
    script_current = original.payload_codec_script == official_script
    interval_current = original.uplink_interval == UPLINK_INTERVAL_SECONDS
    report: dict[str, Any] = {
        "schema_version": 1,
        "operation": "synchronize-em500-pp-profile",
        "recorded_at": _utc_now(),
        "apply": apply,
        "official_source": {
            "repository": "Milesight-IoT/SensorDecoders",
            "commit": OFFICIAL_DECODER_COMMIT,
            "sha256": OFFICIAL_DECODER_SHA256,
        },
        "tenant": manager.tenant_identity(),
        "profile": {
            "id": original.id,
            "name": original.name,
            "created_at": response.created_at.ToJsonString(),
            "updated_at_before": response.updated_at.ToJsonString(),
            "payload_codec_runtime": device_profile_pb2.CodecRuntime.Name(
                original.payload_codec_runtime
            ),
            "uplink_interval_before_seconds": original.uplink_interval,
            "uplink_interval_after_seconds": UPLINK_INTERVAL_SECONDS,
        },
        "assigned_devices": assigned,
        "downlink_queue_count": 0,
        "sample_outputs": sample_outputs,
        "original_sha256": hashlib.sha256(
            original.payload_codec_script.encode("utf-8")
        ).hexdigest(),
        "official_sha256": OFFICIAL_DECODER_SHA256,
        "codec_already_current": script_current,
        "interval_already_current": interval_current,
        "updated": False,
    }
    if not apply or (script_current and interval_current):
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
    updated.payload_codec_script = official_script
    updated.uplink_interval = UPLINK_INTERVAL_SECONDS
    try:
        manager.update_profile(updated)
        persisted = manager.profile_response()
        if persisted.device_profile.payload_codec_script != official_script:
            raise ValueError("Official EM500-PP decoder did not persist exactly")
        if persisted.device_profile.uplink_interval != UPLINK_INTERVAL_SECONDS:
            raise ValueError("EM500-PP uplink interval did not persist exactly")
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
        report = prepare_profile(
            Em500PpProfileManager(load_settings(args.env_file)),
            apply=args.apply,
            snapshot=args.snapshot,
        )
    except (grpc.RpcError, OSError, ValueError) as error:
        print(f"EM500-PP profile synchronization failed: {error}", file=sys.stderr)
        return 1
    if args.report is not None:
        write_json(args.report, report, create_parents=True, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "APPLICATION_NAME",
    "DEVICE_NAME",
    "DEV_EUI",
    "OFFICIAL_DECODER_COMMIT",
    "OFFICIAL_DECODER_PATH",
    "OFFICIAL_DECODER_SHA256",
    "PROFILE_NAME",
    "UPLINK_INTERVAL_SECONDS",
    "Em500PpProfileManager",
    "decode_payload",
    "load_official_decoder",
    "prepare_profile",
    "validate_decoder",
]
