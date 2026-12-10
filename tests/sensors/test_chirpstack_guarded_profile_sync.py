"""Verify the guarded ChirpStack profile change: guards, snapshot, and rollback order."""

from __future__ import annotations

import json
from pathlib import Path

from chirpstack_api.api import device_profile_pb2
import grpc
import pytest

from sensors.chirpstack import guarded_profile_sync as guarded


def _profile(name: str, script: str) -> device_profile_pb2.DeviceProfile:
    """Return one named profile that runs the given decoder."""

    return device_profile_pb2.DeviceProfile(
        id=f"{name}-id", name=name, payload_codec_script=script
    )


class _RpcFailure(grpc.RpcError):
    """Stand in for a ChirpStack call that fails after the server may have acted."""


class _Manager:
    """Hold persisted profiles, record each update, and fail on request."""

    def __init__(self, *profiles: device_profile_pb2.DeviceProfile) -> None:
        self.persisted = {profile.name: profile for profile in profiles}
        self.updates: list[tuple[str, str]] = []
        self.reads: list[str] = []
        self.fail_update_of: str | None = None
        self.fail_every_update_of: set[str] = set()
        self.drop_update_of: str | None = None
        self.assignment = [{"dev_eui": "01"}, {"dev_eui": "02"}]
        self.queues = {"01": 0, "02": 0}

    def profile_response(
        self, profile_name: str
    ) -> device_profile_pb2.GetDeviceProfileResponse:
        """Return a fresh copy of the persisted profile, as gRPC does."""

        self.reads.append(profile_name)
        response = device_profile_pb2.GetDeviceProfileResponse()
        response.device_profile.CopyFrom(self.persisted[profile_name])
        return response

    def tenant_identity(self) -> dict[str, str]:
        """Return a fixed tenant."""

        return {"id": "tenant", "name": "tenant"}

    def assigned_devices(self, profile_id: str) -> list[dict[str, str]]:
        """Return the configured assignment."""

        return self.assignment

    def queue_count(self, dev_eui: str) -> int:
        """Return the configured queue size for the device."""

        return self.queues[dev_eui]

    def update_profile(self, profile: device_profile_pb2.DeviceProfile) -> None:
        """Persist the profile, then fail or drop it when the test asks."""

        self.updates.append((profile.name, profile.payload_codec_script))
        if profile.name in self.fail_every_update_of:
            raise _RpcFailure()
        if profile.name != self.drop_update_of:
            stored = device_profile_pb2.DeviceProfile()
            stored.CopyFrom(profile)
            self.persisted[profile.name] = stored
        if profile.name == self.fail_update_of:
            self.fail_update_of = None
            raise _RpcFailure()


def _same_script(
    target: device_profile_pb2.DeviceProfile, persisted: device_profile_pb2.DeviceProfile
) -> None:
    """Refuse a persisted profile whose decoder differs from its target."""

    if persisted.payload_codec_script != target.payload_codec_script:
        raise ValueError(f"{target.name} decoder did not persist exactly")


def test_replace_profiles_writes_only_changed_targets_and_reads_back_all() -> None:
    """Skip a target equal to its original, but still prove that it persisted."""

    originals = {"a": _profile("a", "old-a"), "b": _profile("b", "same-b")}
    targets = {"a": _profile("a", "new-a"), "b": _profile("b", "same-b")}
    manager = _Manager(*originals.values())

    responses = guarded.replace_profiles(manager, originals, targets, verify=_same_script)

    assert manager.updates == [("a", "new-a")]
    assert manager.reads == ["a", "b"]
    assert responses["a"].device_profile.payload_codec_script == "new-a"


def test_replace_profiles_restores_in_reverse_after_a_failed_read_back() -> None:
    """Restore every written profile, last first, when one target did not persist."""

    originals = {name: _profile(name, f"old-{name}") for name in ("a", "b", "c")}
    targets = {name: _profile(name, f"new-{name}") for name in ("a", "b", "c")}
    manager = _Manager(*originals.values())
    manager.drop_update_of = "b"

    with pytest.raises(ValueError, match="b decoder did not persist exactly"):
        guarded.replace_profiles(manager, originals, targets, verify=_same_script)

    assert manager.updates == [
        ("a", "new-a"),
        ("b", "new-b"),
        ("c", "new-c"),
        ("c", "old-c"),
        ("b", "old-b"),
        ("a", "old-a"),
    ]
    assert {name: p.payload_codec_script for name, p in manager.persisted.items()} == {
        name: f"old-{name}" for name in ("a", "b", "c")
    }


def test_replace_profiles_also_restores_a_profile_whose_update_call_failed() -> None:
    """Restore a profile that ChirpStack applied before the call failed."""

    originals = {name: _profile(name, f"old-{name}") for name in ("a", "b", "c")}
    targets = {name: _profile(name, f"new-{name}") for name in ("a", "b", "c")}
    manager = _Manager(*originals.values())
    manager.fail_update_of = "b"

    with pytest.raises(grpc.RpcError):
        guarded.replace_profiles(manager, originals, targets, verify=_same_script)

    assert manager.updates == [
        ("a", "new-a"),
        ("b", "new-b"),
        ("b", "old-b"),
        ("a", "old-a"),
    ]
    assert manager.persisted["b"].payload_codec_script == "old-b"


def test_replace_profiles_tries_every_restore_and_names_the_unrestored() -> None:
    """Keep restoring after a failed restore, then name each profile left changed."""

    originals = {name: _profile(name, f"old-{name}") for name in ("a", "b", "c")}
    targets = {name: _profile(name, f"new-{name}") for name in ("a", "b", "c")}
    manager = _Manager(*originals.values())
    manager.drop_update_of = "c"

    def fail_restores_of_b(
        target: device_profile_pb2.DeviceProfile, persisted: device_profile_pb2.DeviceProfile
    ) -> None:
        manager.fail_every_update_of = {"b"}
        _same_script(target, persisted)

    with pytest.raises(ValueError, match=r"these profiles were not restored: b$") as error:
        guarded.replace_profiles(manager, originals, targets, verify=fail_restores_of_b)

    assert "c decoder did not persist exactly" in str(error.value)
    assert isinstance(error.value.__cause__, ValueError)
    assert manager.updates == [
        ("a", "new-a"),
        ("b", "new-b"),
        ("c", "new-c"),
        ("c", "old-c"),
        ("b", "old-b"),
        ("a", "old-a"),
    ]
    assert manager.persisted["a"].payload_codec_script == "old-a"
    assert manager.persisted["b"].payload_codec_script == "new-b"


def test_admit_profile_names_unexpected_devices_and_pending_queues() -> None:
    """Admit only the expected assignment, and name every device with a queued downlink."""

    manager = _Manager(_profile("a", "old-a"))
    response, assigned = guarded.admit_profile(manager, "a", manager.assignment)
    assert response.device_profile.name == "a"
    assert assigned == manager.assignment

    with pytest.raises(ValueError, match="^Unexpected devices use a: "):
        guarded.admit_profile(manager, "a", manager.assignment[:1])

    manager.queues["02"] = 3
    with pytest.raises(ValueError, match=r"^a downlink queues must be empty: \{'02': 3\}$"):
        guarded.admit_profile(manager, "a", manager.assignment)


def test_write_profile_snapshot_requires_a_new_path(tmp_path: Path) -> None:
    """Write the caller's snapshot shape once, and refuse a missing or existing path."""

    snapshot = tmp_path / "evidence" / "before.json"
    content = {"device_profile": guarded.profile_json(_profile("a", "old-a"))}

    guarded.write_profile_snapshot(
        snapshot, recorded_at="2026-12-09T00:00:00Z", content=content
    )

    saved = json.loads(snapshot.read_text(encoding="utf-8"))
    assert saved == {
        "schema_version": 1,
        "recorded_at": "2026-12-09T00:00:00Z",
        "device_profile": {"id": "a-id", "name": "a", "payload_codec_script": "old-a"},
    }
    with pytest.raises(ValueError, match="Refusing to overwrite existing snapshot"):
        guarded.write_profile_snapshot(snapshot, recorded_at="later", content=content)
    with pytest.raises(ValueError, match="A snapshot path is required"):
        guarded.write_profile_snapshot(None, recorded_at="later", content=content)
