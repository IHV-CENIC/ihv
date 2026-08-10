"""Synchronize isolated Milesight device profiles through one guarded transaction.

Device commands own their hardware-specific identity and decoder sample validation. This
module owns the shared ChirpStack discovery, exact-assignment guard, rollback snapshot,
profile mutation, persisted readback, and report schema.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from dataclasses import dataclass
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


DecoderValidator = Callable[[str], dict[str, dict[str, Any]]]


@dataclass(frozen=True)
class MilesightProfileContract:
    """Describe one isolated device profile and its pinned decoder.

    Attributes:
        device_label: Stable operator-facing device family label used in errors.
        operation: Report operation identifier retained across dry runs and applies.
        application_name: Exact application expected to own the target device.
        device_name: Exact ChirpStack device name expected on the profile.
        dev_eui: Canonical device EUI used for queue checks and assignment guards.
        profile_name: Exact profile name to discover within the configured tenant.
        uplink_interval_seconds: Canonical declared device cadence.
        decoder_commit: Reviewed upstream SensorDecoders commit.
        decoder_sha256: Expected SHA-256 digest of the repository decoder copy.
        decoder_path: Repository path to the pinned JavaScript decoder.
    """

    device_label: str
    operation: str
    application_name: str
    device_name: str
    dev_eui: str
    profile_name: str
    uplink_interval_seconds: int
    decoder_commit: str
    decoder_sha256: str
    decoder_path: Path

    def expected_assignment(self) -> list[dict[str, str]]:
        """Return the sole device assignment permitted for a live mutation."""

        return [
            {
                "application_name": self.application_name,
                "device_name": self.device_name,
                "dev_eui": self.dev_eui,
            }
        ]


class ProfileManager(Protocol):
    """Describe the ChirpStack operations required by the guarded synchronizer."""

    @property
    def contract(self) -> MilesightProfileContract:
        """Return the exact profile contract bound to these operations."""

        ...

    def profile_response(self) -> device_profile_pb2.GetDeviceProfileResponse:
        """Return the exact current profile and its server timestamps."""

        ...

    def tenant_identity(self) -> dict[str, str]:
        """Return the configured tenant's stable identity."""

        ...

    def assigned_devices(self, profile_id: str) -> list[dict[str, str]]:
        """Return every device currently assigned to the profile."""

        ...

    def queue_count(self) -> int:
        """Return the target device's pending downlink count."""

        ...

    def update_profile(self, profile: device_profile_pb2.DeviceProfile) -> None:
        """Replace the complete profile while preserving unrelated fields."""

        ...


class ChirpStackProfileManager:
    """Provide direct gRPC access for one Milesight profile contract.

    The manager binds profile lookup and queue inspection to the supplied contract so callers
    cannot accidentally discover one device and mutate another.

    Attributes:
        settings: Authenticated ChirpStack endpoint and tenant settings.
        contract: Exact device/profile identity enforced by every operation.
    """

    def __init__(
        self,
        settings: ChirpStackSettings,
        contract: MilesightProfileContract,
    ) -> None:
        """Create gRPC service clients for the configured tenant and profile contract."""

        self.settings = settings
        self.contract = contract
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
        """Return the sole profile whose name exactly matches the contract.

        Raises:
            ValueError: If the tenant does not expose exactly one matching profile.
        """

        listed = self.profiles.List(
            device_profile_pb2.ListDeviceProfilesRequest(
                limit=100,
                tenant_id=self.settings.tenant_id,
                search=self.contract.profile_name,
            ),
            metadata=self.settings.metadata,
            timeout=20,
        )
        matches = [item for item in listed.result if item.name == self.contract.profile_name]
        if len(matches) != 1:
            raise ValueError(
                f"Expected one {self.contract.profile_name} profile, found {len(matches)}"
            )
        return self.profiles.Get(
            device_profile_pb2.GetDeviceProfileRequest(id=matches[0].id),
            metadata=self.settings.metadata,
            timeout=20,
        )

    def assigned_devices(self, profile_id: str) -> list[dict[str, str]]:
        """Return every tenant device assigned to the specified profile."""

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
        """Return the target device's pending downlink count."""

        return self.devices.GetQueue(
            device_pb2.GetDeviceQueueItemsRequest(
                dev_eui=self.contract.dev_eui,
                count_only=True,
            ),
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


def load_pinned_decoder(
    contract: MilesightProfileContract,
    path: Path | None = None,
) -> str:
    """Load a reviewed decoder only when its content hash matches the contract.

    Args:
        contract: Device profile and pinned decoder identity.
        path: Optional alternate path used to validate a candidate decoder.

    Returns:
        The verified JavaScript source.

    Raises:
        OSError: If the selected decoder path cannot be read.
        ValueError: If the decoder content does not match the reviewed digest.
    """

    selected_path = contract.decoder_path if path is None else path
    script = selected_path.read_text(encoding="utf-8")
    digest = hashlib.sha256(script.encode("utf-8")).hexdigest()
    if digest != contract.decoder_sha256:
        raise ValueError(f"Unexpected {contract.device_label} decoder SHA-256: {digest}")
    return script


def execute_decoder(
    script: str,
    payload: bytes,
    *,
    device_label: str,
    f_port: int = 85,
) -> dict[str, Any]:
    """Execute a ChirpStack JavaScript decoder against one payload.

    Args:
        script: Complete JavaScript source defining ``decodeUplink``.
        payload: Raw LoRaWAN payload bytes.
        device_label: Operator-facing label included in invalid-output errors.
        f_port: LoRaWAN application port supplied to the decoder.

    Returns:
        The decoder output containing a mapping-valued ``data`` field.

    Raises:
        ValueError: If Node rejects the script or the output lacks decoded data.
    """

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
        raise ValueError(f"{device_label} decoder did not return a data object")
    return output


def prepare_profile(
    manager: ProfileManager,
    *,
    validate_decoder: DecoderValidator,
    apply: bool,
    snapshot: Path | None = None,
) -> dict[str, Any]:
    """Validate and optionally synchronize one isolated Milesight profile.

    Args:
        manager: ChirpStack operations bound to the exact target profile contract.
        validate_decoder: Device-specific retained-payload contract validator.
        apply: Whether to persist drift after all guards pass.
        snapshot: New path that receives the complete pre-mutation profile.

    Returns:
        Credential-free drift or apply evidence using the stable report schema.

    Raises:
        ValueError: If identity, queue, decoder, snapshot, or readback guards fail.
    """

    contract = manager.contract
    response = manager.profile_response()
    original = response.device_profile
    assigned = manager.assigned_devices(original.id)
    if assigned != contract.expected_assignment():
        raise ValueError(f"Unexpected devices use {contract.profile_name}: {assigned}")
    if manager.queue_count() != 0:
        raise ValueError(
            f"{contract.device_label} downlink queue must be empty before profile mutation"
        )
    official_script = load_pinned_decoder(contract)
    sample_outputs = validate_decoder(official_script)
    script_current = original.payload_codec_script == official_script
    interval_current = original.uplink_interval == contract.uplink_interval_seconds
    report: dict[str, Any] = {
        "schema_version": 1,
        "operation": contract.operation,
        "recorded_at": _utc_now(),
        "apply": apply,
        "official_source": {
            "repository": "Milesight-IoT/SensorDecoders",
            "commit": contract.decoder_commit,
            "sha256": contract.decoder_sha256,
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
            "uplink_interval_after_seconds": contract.uplink_interval_seconds,
        },
        "assigned_devices": assigned,
        "downlink_queue_count": 0,
        "sample_outputs": sample_outputs,
        "original_sha256": hashlib.sha256(
            original.payload_codec_script.encode("utf-8")
        ).hexdigest(),
        "official_sha256": contract.decoder_sha256,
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
    updated.uplink_interval = contract.uplink_interval_seconds
    try:
        manager.update_profile(updated)
        persisted = manager.profile_response()
        if persisted.device_profile.payload_codec_script != official_script:
            raise ValueError(
                f"Official {contract.device_label} decoder did not persist exactly"
            )
        if persisted.device_profile.uplink_interval != contract.uplink_interval_seconds:
            raise ValueError(
                f"{contract.device_label} uplink interval did not persist exactly"
            )
    except (grpc.RpcError, ValueError):
        manager.update_profile(original)
        raise
    report["updated"] = True
    report["profile"]["updated_at_after"] = persisted.updated_at.ToJsonString()
    return report


def run_profile_sync_cli(
    contract: MilesightProfileContract,
    validate_decoder: DecoderValidator,
    argv: Sequence[str] | None = None,
) -> int:
    """Run the shared dry-run-first profile synchronization command.

    Args:
        contract: Exact device profile contract selected by the command module.
        validate_decoder: Device-specific retained-payload contract validator.
        argv: Optional argument sequence; defaults to the current process arguments.

    Returns:
        Zero on a valid dry run or apply, and one on operational failure.
    """

    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    if args.apply and (args.snapshot is None or args.report is None):
        parser.error("--snapshot and --report are required with --apply")
    try:
        report = prepare_profile(
            ChirpStackProfileManager(load_settings(args.env_file), contract),
            validate_decoder=validate_decoder,
            apply=args.apply,
            snapshot=args.snapshot,
        )
    except (grpc.RpcError, OSError, ValueError) as error:
        print(
            f"{contract.device_label} profile synchronization failed: {error}",
            file=sys.stderr,
        )
        return 1
    if args.report is not None:
        write_json(args.report, report, create_parents=True, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


def _utc_now() -> str:
    """Return the current UTC timestamp in report form."""

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


__all__ = [
    "ChirpStackProfileManager",
    "DecoderValidator",
    "MilesightProfileContract",
    "ProfileManager",
    "execute_decoder",
    "load_pinned_decoder",
    "prepare_profile",
    "run_profile_sync_cli",
]
