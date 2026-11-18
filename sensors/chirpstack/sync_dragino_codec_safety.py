#!/usr/bin/env python3
"""Validate and optionally deploy guarded Dragino sensor codecs."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import hashlib
from pathlib import Path
from typing import Any, Protocol

import grpc
from chirpstack_api.api import device_profile_pb2
from google.protobuf.json_format import MessageToDict

from sensors.chirpstack.client import load_settings
from sensors.chirpstack.profile_sync_arguments import parse_profile_sync_args
from sensors.chirpstack.device_management import ChirpStackDeviceManager
from sensors.chirpstack.dragino_codec_safety import harden_dragino_codec
from sensors.chirpstack.dragino_history_codec import add_dragino_history_codec
from sensors.chirpstack.history_recovery import decode_se01_history
from sensors.chirpstack.milesight_profile_decoder import execute_decoder
from common.io.json_helpers import run_json_report_command, write_json
from common.values.time_helpers import utc_now_iso


PROFILE_ASSIGNMENTS: Mapping[str, tuple[tuple[str, str, str], ...]] = {
    "SDI-12-LS": (
        ("SDI-12-LS", "SDI-12-LS-US915-1", "a8404111f05c5ef9"),
        ("SDI-12-LS", "SDI-12-LS-US915-5", "a840412d525f1056"),
        ("SDI-12-LS", "SDI-12-LS-US915-4", "a840415a365f1055"),
        ("SDI-12-LS", "SDI-12-LS-US915-3", "a8404166ab5c5efb"),
        ("SDI-12-LS", "SDI-12-LS-US915-2", "a8404185fc5c53fe"),
    ),
    "SDI-12-LS-Apogee": (("SDI-12-LS", "SDI-12-LS-US915-6", "a8404117585fd05d"),),
    "SE01-LS": (
        ("SE01-LS-3", "SE01-LS-3", "a8404101e35dd92b"),
        ("SE01-LS-4", "SE01-LS-4", "a840412f365dd933"),
        ("SE01-LS-1", "SE01-LS-1", "a8404169155dcab2"),
        ("SE01-LS-2", "SE01-LS-2", "a84041d4915dcaab"),
    ),
    "SE0X-LS": (
        ("SE0X-LS", "SE0X-LS-3", "a840417c755dd3cf"),
        ("SE0X-LS", "SE0X-LS-2", "a840418ea85dcd91"),
        ("SE0X-LS", "SE0X-LS-1", "a84041d7245dcd90"),
        ("SE0X-LS", "SE0X-LS-4", "a84041d8ec5dcd94"),
    ),
}
_SDI_NORMAL = bytes.fromhex("0d6201f10b092d3535352e302032312e")
_SDI_BAD_BATTERY = bytes.fromhex("1c2001f10b092d3534312e372032352e")
_SDI_HISTORY = bytes.fromhex("6a96186c100d4401f10b092d3632332e392032362e")
_SE01_SENTINEL = bytes.fromhex("0d620ccc006408fc006400")
_SE01_HISTORY = bytes.fromhex("05a708600022806abb58f4")
_SE0X_SENTINEL = bytes.fromhex("0d620ccc00000000000000000000000000")


class _ProfileManager(Protocol):
    """Describe the shared live profile operations used by this transaction."""

    def profile_response(
        self, profile_name: str
    ) -> device_profile_pb2.GetDeviceProfileResponse:
        """Read one device profile and its timestamps by name."""

    def tenant_identity(self) -> dict[str, str]:
        """Return the tenant identity recorded in the report."""

    def assigned_devices(self, profile_id: str) -> list[dict[str, str]]:
        """List every device currently using one device profile."""

    def queue_count(self, dev_eui: str) -> int:
        """Count the downlinks still queued for one device."""

    def update_profile(self, profile: device_profile_pb2.DeviceProfile) -> None:
        """Replace one device profile, used for both the update and the rollback."""


def expected_assignment(profile_name: str) -> list[dict[str, str]]:
    """Return the exact devices permitted to use one mutable profile."""

    return sorted(
        (
            {
                "application_name": application_name,
                "device_name": device_name,
                "dev_eui": dev_eui,
            }
            for application_name, device_name, dev_eui in PROFILE_ASSIGNMENTS[profile_name]
        ),
        key=lambda item: item["dev_eui"],
    )


def validate_hardened_codec(profile_name: str, script: str) -> dict[str, Any]:
    """Exercise exact observed payloads against a hardened live codec."""

    if profile_name in {"SDI-12-LS", "SDI-12-LS-Apogee"}:
        normal = execute_decoder(script, _SDI_NORMAL, device_label=profile_name, f_port=2)[
            "data"
        ]
        invalid_battery = execute_decoder(
            script,
            _SDI_BAD_BATTERY,
            device_label=profile_name,
            f_port=2,
        )["data"]
        history = execute_decoder(
            script,
            _SDI_HISTORY,
            device_label=profile_name,
            f_port=6,
        )["data"]
        if normal.get("BatV") != 3.426:
            raise ValueError(f"{profile_name} valid battery did not remain 3.426 V")
        if "BatV" in invalid_battery:
            raise ValueError(f"{profile_name} retained the 7.2 V battery sentinel")
        if history:
            raise ValueError(f"{profile_name} decoded unsupported FPort 6 telemetry")
        history_records = execute_decoder(
            script, _SDI_HISTORY, device_label=profile_name, f_port=3
        )["data"].get("history")
        normal_from_history = execute_decoder(
            script, _SDI_HISTORY[5:], device_label=profile_name, f_port=2
        )["data"]
        if history_records != [
            {
                "timestamp_ms": int.from_bytes(_SDI_HISTORY[:4], "big") * 1000,
                "values": normal_from_history,
            }
        ]:
            raise ValueError(f"{profile_name} history did not preserve source time and keys")
        return {
            "valid_fport_2": normal,
            "batv_sentinel_fport_2": invalid_battery,
            "unsupported_fport_6": history,
            "timestamped_fport_3": history_records,
        }

    sample = _SE01_SENTINEL if profile_name == "SE01-LS" else _SE0X_SENTINEL
    decoded = execute_decoder(script, sample, device_label=profile_name, f_port=2)["data"]
    if "temp_DS18B20" in decoded:
        raise ValueError(f"{profile_name} retained the 327.6 C DS18B20 sentinel")
    if decoded.get("externalTemperatureSensorAvailable") is not False:
        raise ValueError(f"{profile_name} omitted disconnected DS18B20 availability")
    samples = {"ds18b20_sentinel_fport_2": decoded}
    if profile_name == "SE01-LS":
        expected = decode_se01_history(_SE01_HISTORY)[0]
        history_records = execute_decoder(
            script, _SE01_HISTORY, device_label=profile_name, f_port=3
        )["data"].get("history")
        if history_records != [
            {
                "timestamp_ms": expected.timestamp_ms,
                "values": {
                    key.removeprefix("data_"): value for key, value in expected.values.items()
                },
            }
        ]:
            raise ValueError("SE01-LS history did not preserve source time and keys")
        samples["timestamped_fport_3"] = history_records
    return samples


def prepare_profiles(
    manager: _ProfileManager,
    *,
    apply: bool,
    snapshot: Path | None = None,
) -> dict[str, Any]:
    """Validate and optionally update all guarded Dragino profiles atomically."""

    originals: dict[str, device_profile_pb2.DeviceProfile] = {}
    hardened: dict[str, str] = {}
    profiles: list[dict[str, Any]] = []
    recorded_at = utc_now_iso()
    for profile_name in PROFILE_ASSIGNMENTS:
        original, patched, record = _plan_profile(manager, profile_name)
        originals[profile_name] = original
        hardened[profile_name] = patched
        profiles.append(record)

    report: dict[str, Any] = {
        "schema_version": 1,
        "operation": "synchronize-dragino-codec-safety",
        "recorded_at": recorded_at,
        "apply": apply,
        "tenant": manager.tenant_identity(),
        "profiles": profiles,
    }
    pending = [profile for profile in profiles if not profile["already_current"]]
    if not apply or not pending:
        return report

    _write_original_snapshot(snapshot, originals, recorded_at=recorded_at)
    _apply_hardened_profiles(manager, profiles, originals=originals, hardened=hardened)
    return report


def _plan_profile(
    manager: _ProfileManager,
    profile_name: str,
) -> tuple[device_profile_pb2.DeviceProfile, str, dict[str, Any]]:
    """Check one profile's preconditions and plan its hardened decoder.

    Both preconditions guard the mutation. An unexpected device on the profile means
    the change would reach a device nobody approved, and a pending downlink means a
    device would receive a command built by the decoder being replaced.

    Args:
        manager: Live profile transport.
        profile_name: Guarded Dragino profile name.

    Returns:
        The original profile, its hardened decoder, and the report record.

    Raises:
        ValueError: If the assigned devices differ from the expected set, a queue is
            not empty, or the hardened decoder fails validation.
        grpc.RpcError: If ChirpStack rejects a read.
    """

    response = manager.profile_response(profile_name)
    original = response.device_profile
    assigned = manager.assigned_devices(original.id)
    expected = expected_assignment(profile_name)
    if assigned != expected:
        raise ValueError(f"Unexpected devices use {profile_name}: {assigned}")
    nonempty_queues = {
        item["dev_eui"]: count
        for item in assigned
        if (count := manager.queue_count(item["dev_eui"])) != 0
    }
    if nonempty_queues:
        raise ValueError(f"{profile_name} downlink queues must be empty: {nonempty_queues}")
    guarded, changes = harden_dragino_codec(profile_name, original.payload_codec_script)
    patched, history_added = add_dragino_history_codec(profile_name, guarded)
    sample_outputs = validate_hardened_codec(profile_name, patched)
    record = {
        "id": original.id,
        "name": original.name,
        "created_at": response.created_at.ToJsonString(),
        "updated_at_before": response.updated_at.ToJsonString(),
        "assigned_devices": assigned,
        "downlink_queue_count": 0,
        "original_sha256": _sha256(original.payload_codec_script),
        "hardened_sha256": _sha256(patched),
        "new_guards": [*changes, *(["timestamped-fport3-history"] if history_added else [])],
        "already_current": original.payload_codec_script == patched,
        "sample_outputs": sample_outputs,
        "updated": False,
    }
    return original, patched, record


def _write_original_snapshot(
    snapshot: Path | None,
    originals: Mapping[str, device_profile_pb2.DeviceProfile],
    *,
    recorded_at: str,
) -> None:
    """Record every original profile before the first live update.

    The snapshot is the only copy of the replaced decoders that survives the process,
    so it is written before any mutation and never over an existing file.

    Args:
        snapshot: Destination path, required once a mutation will run.
        originals: Original profiles keyed by profile name.
        recorded_at: Run timestamp shared with the report.

    Raises:
        ValueError: If no path was given, or the path already exists.
    """

    if snapshot is None:
        raise ValueError("A snapshot path is required for live profile mutation")
    if snapshot.exists():
        raise ValueError(f"Refusing to overwrite existing snapshot: {snapshot}")
    write_json(
        snapshot,
        {
            "schema_version": 1,
            "recorded_at": recorded_at,
            "device_profiles": {
                name: MessageToDict(profile, preserving_proto_field_name=True)
                for name, profile in originals.items()
            },
        },
        create_parents=True,
        sort_keys=True,
    )


def _apply_hardened_profiles(
    manager: _ProfileManager,
    profiles: Sequence[dict[str, Any]],
    *,
    originals: Mapping[str, device_profile_pb2.DeviceProfile],
    hardened: Mapping[str, str],
) -> None:
    """Update every pending profile, prove each one persisted, and roll back on failure.

    The updates run first and the read-back proof runs second, so a decoder that did
    not persist exactly is caught while every update is still reversible. Any failure
    restores the originals in reverse order, which leaves the fleet on the decoders it
    started with.

    Args:
        manager: Live profile transport.
        profiles: Report records, updated in place with each profile's outcome.
        originals: Original profiles keyed by profile name.
        hardened: Hardened decoders keyed by profile name.

    Raises:
        ValueError: If a hardened decoder did not persist exactly.
        grpc.RpcError: If ChirpStack rejects an update or a read.
    """

    updated_names: list[str] = []
    try:
        for profile in profiles:
            name = profile["name"]
            if profile["already_current"]:
                continue
            updated = device_profile_pb2.DeviceProfile()
            updated.CopyFrom(originals[name])
            updated.payload_codec_script = hardened[name]
            manager.update_profile(updated)
            updated_names.append(name)
        for profile in profiles:
            name = profile["name"]
            persisted = manager.profile_response(name)
            if persisted.device_profile.payload_codec_script != hardened[name]:
                raise ValueError(f"Hardened {name} decoder did not persist exactly")
            profile["updated"] = name in updated_names
            profile["updated_at_after"] = persisted.updated_at.ToJsonString()
    except (grpc.RpcError, ValueError):
        for name in reversed(updated_names):
            manager.update_profile(originals[name])
        raise


def _sha256(value: str) -> str:
    """Return the hexadecimal SHA-256 digest of one decoder script."""

    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def main(argv: Sequence[str] | None = None) -> int:
    """Run the dry-run-first guarded Dragino codec synchronization command."""

    args = parse_profile_sync_args(argv, description=__doc__)
    return run_json_report_command(
        lambda: prepare_profiles(
            ChirpStackDeviceManager(load_settings(args.env_file)),
            apply=args.apply,
            snapshot=args.snapshot,
        ),
        output_path=args.report,
        failure_prefix="Dragino codec safety synchronization failed",
        handled_errors=(grpc.RpcError, OSError, ValueError),
    )


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "PROFILE_ASSIGNMENTS",
    "expected_assignment",
    "main",
    "prepare_profiles",
    "validate_hardened_codec",
]
