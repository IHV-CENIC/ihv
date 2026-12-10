"""Synchronize one isolated Milesight profile to its pinned decoder and uplink interval.

Direct owners provide the device/profile contracts and reviewed decoder execution.
:mod:`sensors.chirpstack.guarded_profile_sync` owns the guards, the snapshot, the verified
update with rollback, and the dry-run-first command. This module owns the Milesight target,
its read-back checks, and the evidence report.
"""

from __future__ import annotations

from collections.abc import Sequence
import hashlib
from pathlib import Path
from typing import Any

from chirpstack_api.api import device_profile_pb2

import sensors.chirpstack.guarded_profile_sync as _guarded
import sensors.chirpstack.milesight_profile_contracts as _contracts
import sensors.chirpstack.milesight_profile_decoder as _profile_decoder
from common.values.time_helpers import utc_now_iso


def prepare_profile(
    manager: _guarded.ProfileManager,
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
        ValueError: If identity, queue, decoder, snapshot, or read-back guards fail, or a
            restore fails.
        grpc.RpcError: If ChirpStack rejects a read or an update.
        OSError: If the snapshot cannot be written.
    """

    response, assigned = _guarded.admit_profile(
        manager, contract.profile_name, contract.expected_assignment()
    )
    original = response.device_profile
    official_script = _profile_decoder.load_pinned_decoder(contract)
    sample_outputs = validate_decoder(official_script)
    script_current = original.payload_codec_script == official_script
    interval_current = original.uplink_interval == contract.uplink_interval_seconds
    report: dict[str, Any] = {
        "schema_version": 1,
        "operation": contract.operation,
        "recorded_at": utc_now_iso(),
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
    _guarded.write_profile_snapshot(
        snapshot,
        recorded_at=report["recorded_at"],
        content={"device_profile": _guarded.profile_json(original)},
    )
    updated = device_profile_pb2.DeviceProfile()
    updated.CopyFrom(original)
    updated.payload_codec_script = official_script
    updated.uplink_interval = contract.uplink_interval_seconds

    def verify(
        target: device_profile_pb2.DeviceProfile, persisted: device_profile_pb2.DeviceProfile
    ) -> None:
        if persisted.payload_codec_script != target.payload_codec_script:
            raise ValueError(
                f"Official {contract.device_label} decoder did not persist exactly"
            )
        if persisted.uplink_interval != target.uplink_interval:
            raise ValueError(
                f"{contract.device_label} uplink interval did not persist exactly"
            )

    name = contract.profile_name
    persisted = _guarded.replace_profiles(
        manager, {name: original}, {name: updated}, verify=verify
    )[name]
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

    return _guarded.run_profile_sync(
        argv,
        lambda manager, *, apply, snapshot: prepare_profile(
            manager,
            contract,
            validate_decoder=validate_decoder,
            apply=apply,
            snapshot=snapshot,
        ),
        failure_prefix=f"{contract.device_label} profile synchronization failed",
    )


__all__ = ["prepare_profile", "run_profile_sync_cli"]
