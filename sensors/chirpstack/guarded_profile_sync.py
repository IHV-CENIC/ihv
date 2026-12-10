"""Change ChirpStack device profiles behind guards, a snapshot, and a verified rollback.

A guarded profile change admits a profile only when exactly the approved devices use it and
none of them has a queued downlink. It records every original profile before the first
update, writes each changed target, reads every target back, and restores the originals in
reverse order when any step fails. The Milesight and Dragino profile synchronizers supply
their targets, read-back checks, snapshot shape, and report. This module owns the rest,
including the dry-run-first command runner.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol

import grpc
from chirpstack_api.api import device_profile_pb2
from google.protobuf.json_format import MessageToDict

from sensors.chirpstack.client import load_settings
from sensors.chirpstack.device_management import ChirpStackDeviceManager
from sensors.chirpstack.profile_sync_arguments import parse_profile_sync_args
from common.io.json_helpers import run_json_report_command, write_json


class ProfileManager(Protocol):
    """Describe the live ChirpStack operations that a guarded profile synchronization uses."""

    def profile_response(
        self, profile_name: str
    ) -> device_profile_pb2.GetDeviceProfileResponse:
        """Read the sole profile with this exact name, with its server timestamps."""

        ...

    def tenant_identity(self) -> dict[str, str]:
        """Return the configured tenant's stable identity for the report."""

        ...

    def assigned_devices(self, profile_id: str) -> list[dict[str, str]]:
        """List every device that currently uses the profile."""

        ...

    def queue_count(self, dev_eui: str) -> int:
        """Count the downlinks still queued for one device."""

        ...

    def update_profile(self, profile: device_profile_pb2.DeviceProfile) -> None:
        """Replace one complete profile, for both the change and the rollback."""

        ...


def admit_profile(
    manager: ProfileManager,
    profile_name: str,
    expected_assignment: Sequence[Mapping[str, str]],
) -> tuple[device_profile_pb2.GetDeviceProfileResponse, list[dict[str, str]]]:
    """Read one profile and admit it only for its approved devices with empty queues.

    An unexpected device means the change would reach a device nobody approved. A queued
    downlink means a device would get a command that the replaced decoder built.

    Args:
        manager: Live profile transport.
        profile_name: Exact profile name.
        expected_assignment: The only device assignment that the change may reach.

    Returns:
        The profile response and its assigned devices.

    Raises:
        ValueError: If the assigned devices differ from the expected set, or a queue is
            not empty.
        grpc.RpcError: If ChirpStack rejects a read.
    """

    response = manager.profile_response(profile_name)
    assigned = manager.assigned_devices(response.device_profile.id)
    if assigned != list(expected_assignment):
        raise ValueError(f"Unexpected devices use {profile_name}: {assigned}")
    nonempty_queues = {
        item["dev_eui"]: count
        for item in assigned
        if (count := manager.queue_count(item["dev_eui"])) != 0
    }
    if nonempty_queues:
        raise ValueError(f"{profile_name} downlink queues must be empty: {nonempty_queues}")
    return response, assigned


def profile_json(profile: device_profile_pb2.DeviceProfile) -> dict[str, Any]:
    """Return one complete profile as JSON with protobuf field names.

    Args:
        profile: Device profile to record.

    Returns:
        The profile fields keyed by their protobuf names.
    """

    return MessageToDict(profile, preserving_proto_field_name=True)


def write_profile_snapshot(
    snapshot: Path | None,
    *,
    recorded_at: str,
    content: Mapping[str, Any],
) -> None:
    """Record the original profiles before the first live update.

    The snapshot is the only copy of the replaced profiles that survives the process, so
    it is written before any update and never over an existing file.

    Args:
        snapshot: Destination path, required once an update will run.
        recorded_at: Run timestamp shared with the report.
        content: The original profiles, in the caller's stable snapshot shape.

    Raises:
        ValueError: If no path was given, or the path already exists.
        OSError: If the snapshot cannot be written.
    """

    if snapshot is None:
        raise ValueError("A snapshot path is required for live profile mutation")
    if snapshot.exists():
        raise ValueError(f"Refusing to overwrite existing snapshot: {snapshot}")
    write_json(
        snapshot,
        {**content, "schema_version": 1, "recorded_at": recorded_at},
        create_parents=True,
        sort_keys=True,
    )


def replace_profiles(
    manager: ProfileManager,
    originals: Mapping[str, device_profile_pb2.DeviceProfile],
    targets: Mapping[str, device_profile_pb2.DeviceProfile],
    *,
    verify: Callable[
        [device_profile_pb2.DeviceProfile, device_profile_pb2.DeviceProfile], None
    ],
) -> dict[str, device_profile_pb2.GetDeviceProfileResponse]:
    """Write each changed target, prove every target persisted, and roll back on failure.

    The updates run first and the read-back runs second, so a target that did not persist
    is caught while every update is still reversible. Any failure restores the originals
    in reverse order. The restore includes a profile whose update call failed, because
    ChirpStack can apply an update and still fail the call. A failed restore does not stop
    the other restores.

    Args:
        manager: Live profile transport.
        originals: Original profiles keyed by profile name.
        targets: Wanted profiles keyed by profile name. A target equal to its original is
            not written, but it is still read back.
        verify: Called with each target and its persisted profile. Raises ``ValueError``
            when they differ in a field the caller changes.

    Returns:
        The read-back response of every target, keyed by profile name.

    Raises:
        ValueError: If ``verify`` rejects a persisted profile, or a restore failed. The
            restore message names each profile left unrestored.
        grpc.RpcError: If ChirpStack rejects an update or a read, and every restore ran.
    """

    attempted: list[str] = []
    try:
        for name, target in targets.items():
            if target == originals[name]:
                continue
            attempted.append(name)
            manager.update_profile(target)
        persisted: dict[str, device_profile_pb2.GetDeviceProfileResponse] = {}
        for name in targets:
            persisted[name] = manager.profile_response(name)
            verify(targets[name], persisted[name].device_profile)
    except (grpc.RpcError, ValueError) as error:
        unrestored = _restore_profiles(manager, originals, reversed(attempted))
        if unrestored:
            raise ValueError(
                f"Profile change failed ({error}) and these profiles were not restored: "
                + ", ".join(unrestored)
            ) from error
        raise
    return persisted


def _restore_profiles(
    manager: ProfileManager,
    originals: Mapping[str, device_profile_pb2.DeviceProfile],
    names: Iterable[str],
) -> list[str]:
    """Write back each original profile, and keep going after a failed restore.

    Args:
        manager: Live profile transport.
        originals: Original profiles keyed by profile name.
        names: Profiles to restore, in restore order.

    Returns:
        The names whose restore failed, in restore order.
    """

    unrestored: list[str] = []
    for name in names:
        try:
            manager.update_profile(originals[name])
        except (grpc.RpcError, ValueError):
            unrestored.append(name)
    return unrestored


class PrepareProfiles(Protocol):
    """Build one synchronization report, and apply the change when asked."""

    def __call__(
        self, manager: ProfileManager, *, apply: bool, snapshot: Path | None
    ) -> dict[str, Any]:
        """Return the report for one dry run or apply."""

        ...


def run_profile_sync(
    argv: Sequence[str] | None,
    prepare: PrepareProfiles,
    *,
    failure_prefix: str,
    description: str | None = None,
) -> int:
    """Run one dry-run-first guarded profile synchronization command.

    Args:
        argv: Argument sequence, or the current process arguments when ``None``.
        prepare: Builds the report from the live manager. It applies the change only when
            ``apply`` is set, and then needs the ``snapshot`` path.
        failure_prefix: Message prefix for a handled failure.
        description: The command's optional help description.

    Returns:
        Zero on a valid dry run or apply, and one on a handled operational failure.

    Raises:
        SystemExit: If the arguments are invalid, or apply lacks a snapshot or report path.
            No settings load before this check.
    """

    args = parse_profile_sync_args(argv, description=description)
    return run_json_report_command(
        lambda: prepare(
            ChirpStackDeviceManager(load_settings(args.env_file)),
            apply=args.apply,
            snapshot=args.snapshot,
        ),
        output_path=args.report,
        failure_prefix=failure_prefix,
        handled_errors=(grpc.RpcError, OSError, ValueError),
    )


__all__ = [
    "PrepareProfiles",
    "ProfileManager",
    "admit_profile",
    "profile_json",
    "replace_profiles",
    "run_profile_sync",
    "write_profile_snapshot",
]
