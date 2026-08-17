"""Guard and orchestrate isolated Milesight profile synchronization transactions.

Direct owners provide the device/profile contracts, ChirpStack gRPC access, and reviewed
decoder execution. This module composes those dependencies into rollback-safe mutation,
persisted readback, evidence reporting, and the shared dry-run-first CLI.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from typing import Any, Protocol

import grpc
from chirpstack_api.api import device_profile_pb2
from google.protobuf.json_format import MessageToDict

from dashboard.chirpstack.client import load_settings
import dashboard.chirpstack.device_management as _device_management
import dashboard.chirpstack.milesight_profile_contracts as _contracts
import dashboard.chirpstack.milesight_profile_decoder as _profile_decoder
from scripts.json_helpers import write_json


class _ProfileManager(Protocol):
    """Describe the generic ChirpStack operations required by profile synchronization."""

    def profile_response(
        self,
        profile_name: str,
    ) -> device_profile_pb2.GetDeviceProfileResponse:
        """Return the sole exact-name profile with server timestamps."""

        ...

    def tenant_identity(self) -> dict[str, str]:
        """Return the configured tenant's stable identity."""

        ...

    def assigned_devices(self, profile_id: str) -> list[dict[str, str]]:
        """Return every device currently assigned to the profile."""

        ...

    def queue_count(self, dev_eui: str) -> int:
        """Return the target device's pending downlink count."""

        ...

    def update_profile(self, profile: device_profile_pb2.DeviceProfile) -> None:
        """Replace the complete profile while preserving unrelated fields."""

        ...


def prepare_profile(
    manager: _ProfileManager,
    contract: _contracts.MilesightProfileContract,
    *,
    validate_decoder: _contracts.DecoderValidator,
    apply: bool,
    snapshot: Path | None = None,
) -> dict[str, Any]:
    """Validate and optionally synchronize one isolated Milesight profile.

    Args:
        manager: Shared ChirpStack device and profile resource owner.
        contract: Exact target profile, assignment, and decoder contract.
        validate_decoder: Device-specific retained-payload contract validator.
        apply: Whether to persist drift after all guards pass.
        snapshot: New path that receives the complete pre-mutation profile.

    Returns:
        Credential-free drift or apply evidence using the stable report schema.

    Raises:
        ValueError: If identity, queue, decoder, snapshot, or readback guards fail.
    """

    response = manager.profile_response(contract.profile_name)
    original = response.device_profile
    assigned = manager.assigned_devices(original.id)
    if assigned != contract.expected_assignment():
        raise ValueError(f"Unexpected devices use {contract.profile_name}: {assigned}")
    if manager.queue_count(contract.dev_eui) != 0:
        raise ValueError(
            f"{contract.device_label} downlink queue must be empty before profile mutation"
        )
    official_script = _profile_decoder.load_pinned_decoder(contract)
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
        persisted = manager.profile_response(contract.profile_name)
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
    contract: _contracts.MilesightProfileContract,
    validate_decoder: _contracts.DecoderValidator,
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
            _device_management.ChirpStackDeviceManager(load_settings(args.env_file)),
            contract,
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


__all__ = ["prepare_profile", "run_profile_sync_cli"]
