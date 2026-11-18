"""Protect guarded Dragino codec hardening and live profile transactions."""

from __future__ import annotations

import json
from pathlib import Path

from chirpstack_api.api import device_profile_pb2
import pytest

from sensors.chirpstack.dragino_codec_safety import harden_dragino_codec
from sensors.chirpstack.milesight_profile_decoder import execute_decoder
from sensors.chirpstack import sync_dragino_codec_safety as synchronizer


SDI_CODEC = """function decodeUplink(input) {
    return { data: Decode(input.fPort, input.bytes, input.variables) };
}
function Decode(fPort, bytes, variables) {
  var decode={};
  decode.BatV= ((bytes[0]<<8 | bytes[1])&0x7FFF)/1000;
  decode.Payver=bytes[2];
  return decode;
}
"""
SE01_CODEC = """function decodeUplink(input) {
  return {data: Decode(input.fPort, input.bytes)};
}
function Decode(fPort, bytes) {
  var decode={};
  var value=bytes[2]<<8 | bytes[3];
  decode.temp_DS18B20=Number((value/10).toFixed(2));//DS18B20,temperature
  return decode;
}
"""
SE0X_CODEC = """function decodeUplink(input) {
  var data={};
  var value=input.bytes[2]<<8 | input.bytes[3];
  data.temp_DS18B20=Number((value/10).toFixed(2));//DS18B20,temperature
  return {data: data};
}
"""


def test_sdi_hardening_rejects_history_and_removes_only_bad_battery() -> None:
    """Allow documented live ports while withholding exact 7.2 V corruption."""

    hardened, changes = harden_dragino_codec("SDI-12-LS", SDI_CODEC)

    assert changes == ("documented-fport-allowlist", "batv-7.2-sentinel")
    assert execute_decoder(
        hardened,
        bytes.fromhex("0d6201"),
        device_label="SDI-12-LS",
        f_port=2,
    )["data"] == {"BatV": 3.426, "Payver": 1}
    assert execute_decoder(
        hardened,
        bytes.fromhex("1c2001"),
        device_label="SDI-12-LS",
        f_port=2,
    )["data"] == {"Payver": 1}
    assert (
        execute_decoder(
            hardened,
            bytes.fromhex("6a96186c100d4401"),
            device_label="SDI-12-LS",
            f_port=6,
        )["data"]
        == {}
    )
    assert harden_dragino_codec("SDI-12-LS", hardened) == (hardened, ())


@pytest.mark.parametrize(
    ("profile_name", "script"),
    (("SE01-LS", SE01_CODEC), ("SE0X-LS", SE0X_CODEC)),
)
def test_soil_hardening_replaces_ds18b20_sentinel_with_availability(
    profile_name: str,
    script: str,
) -> None:
    """Keep the invalid temperature out of every sink without losing probe state."""

    hardened, changes = harden_dragino_codec(profile_name, script)

    assert changes == ("ds18b20-327.6-sentinel",)
    assert execute_decoder(
        hardened,
        bytes.fromhex("00000ccc"),
        device_label=profile_name,
        f_port=2,
    )["data"] == {"externalTemperatureSensorAvailable": False}
    assert execute_decoder(
        hardened,
        bytes.fromhex("000000ca"),
        device_label=profile_name,
        f_port=2,
    )["data"] == {
        "temp_DS18B20": 20.2,
        "externalTemperatureSensorAvailable": True,
    }
    assert harden_dragino_codec(profile_name, hardened) == (hardened, ())


def _profile_response(
    profile_name: str,
    script: str,
) -> device_profile_pb2.GetDeviceProfileResponse:
    """Build a ChirpStack device profile response carrying one JavaScript codec."""

    response = device_profile_pb2.GetDeviceProfileResponse()
    response.device_profile.id = f"{profile_name}-id"
    response.device_profile.name = profile_name
    response.device_profile.payload_codec_runtime = device_profile_pb2.JS
    response.device_profile.payload_codec_script = script
    response.created_at.FromJsonString("2026-08-01T00:00:00Z")
    response.updated_at.FromJsonString("2026-08-01T00:00:00Z")
    return response


class _Manager:
    """Retain complete fake profiles for transaction and rollback assertions."""

    def __init__(self) -> None:
        self.responses = {
            profile_name: _profile_response(profile_name, f"source-{profile_name}")
            for profile_name in synchronizer.PROFILE_ASSIGNMENTS
        }
        self.updates: list[tuple[str, str]] = []
        self.fail_readback_for: str | None = None

    def profile_response(
        self, profile_name: str
    ) -> device_profile_pb2.GetDeviceProfileResponse:
        response = self.responses[profile_name]
        if self.fail_readback_for == profile_name and self.updates:
            response.device_profile.payload_codec_script = "did-not-persist"
        return response

    def tenant_identity(self) -> dict[str, str]:
        return {"id": "tenant", "name": "Iron Horse Vineyards"}

    def assigned_devices(self, profile_id: str) -> list[dict[str, str]]:
        name = profile_id.removesuffix("-id")
        return synchronizer.expected_assignment(name)

    def queue_count(self, dev_eui: str) -> int:
        return 0

    def update_profile(self, profile: device_profile_pb2.DeviceProfile) -> None:
        self.updates.append((profile.name, profile.payload_codec_script))
        self.responses[profile.name].device_profile.CopyFrom(profile)


def test_profile_apply_snapshots_updates_and_verifies_all_profiles(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Snapshot every original before replacing and rereading each drifted codec."""

    manager = _Manager()
    monkeypatch.setattr(
        synchronizer,
        "harden_dragino_codec",
        lambda name, script: (f"{script}-hardened", (f"guard-{name}",)),
    )
    monkeypatch.setattr(
        synchronizer, "add_dragino_history_codec", lambda _name, script: (script, False)
    )
    monkeypatch.setattr(synchronizer, "validate_hardened_codec", lambda _name, _script: {})
    snapshot = tmp_path / "before.json"

    report = synchronizer.prepare_profiles(manager, apply=True, snapshot=snapshot)

    assert [name for name, _script in manager.updates] == list(
        synchronizer.PROFILE_ASSIGNMENTS
    )
    assert all(profile["updated"] is True for profile in report["profiles"])
    saved = json.loads(snapshot.read_text(encoding="utf-8"))
    assert set(saved["device_profiles"]) == set(synchronizer.PROFILE_ASSIGNMENTS)
    assert saved["device_profiles"]["SE01-LS"]["payload_codec_script"] == ("source-SE01-LS")


def test_profile_apply_rolls_back_every_prior_update_on_failed_readback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Restore all changed profiles when any persisted codec differs."""

    manager = _Manager()
    manager.fail_readback_for = "SE01-LS"
    monkeypatch.setattr(
        synchronizer,
        "harden_dragino_codec",
        lambda name, script: (f"{script}-hardened", (f"guard-{name}",)),
    )
    monkeypatch.setattr(
        synchronizer, "add_dragino_history_codec", lambda _name, script: (script, False)
    )
    monkeypatch.setattr(synchronizer, "validate_hardened_codec", lambda _name, _script: {})

    with pytest.raises(ValueError, match="Hardened SE01-LS decoder did not persist"):
        synchronizer.prepare_profiles(
            manager,
            apply=True,
            snapshot=tmp_path / "before.json",
        )

    update_names = [name for name, _script in manager.updates]
    assert update_names[:4] == list(synchronizer.PROFILE_ASSIGNMENTS)
    assert update_names[4:] == list(reversed(tuple(synchronizer.PROFILE_ASSIGNMENTS)))


def _hardening_stub(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace the codec hardening and validation with deterministic stand-ins."""

    monkeypatch.setattr(
        synchronizer,
        "harden_dragino_codec",
        lambda name, script: (f"{script}-hardened", (f"guard-{name}",)),
    )
    monkeypatch.setattr(
        synchronizer, "add_dragino_history_codec", lambda _name, script: (script, False)
    )
    monkeypatch.setattr(synchronizer, "validate_hardened_codec", lambda _name, _script: {})


def test_profile_plan_refuses_an_unexpected_device_assignment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Never rewrite a decoder that reaches a device nobody approved."""

    manager = _Manager()
    _hardening_stub(monkeypatch)
    monkeypatch.setattr(
        manager,
        "assigned_devices",
        lambda _profile_id: [{"dev_eui": "ffff", "name": "stranger", "id": "x"}],
    )

    with pytest.raises(ValueError, match="Unexpected devices use"):
        synchronizer.prepare_profiles(manager, apply=False)

    assert manager.updates == []


def test_profile_plan_refuses_a_pending_downlink(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never replace a decoder while a device still holds a queued command."""

    manager = _Manager()
    _hardening_stub(monkeypatch)
    monkeypatch.setattr(manager, "queue_count", lambda dev_eui: 2)

    with pytest.raises(ValueError, match="downlink queues must be empty"):
        synchronizer.prepare_profiles(manager, apply=False)

    assert manager.updates == []


def test_profile_apply_requires_a_snapshot_destination(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Refuse a live mutation that would leave no copy of the replaced decoders."""

    manager = _Manager()
    _hardening_stub(monkeypatch)

    with pytest.raises(ValueError, match="snapshot path is required"):
        synchronizer.prepare_profiles(manager, apply=True)

    assert manager.updates == []


def test_profile_apply_refuses_to_overwrite_an_existing_snapshot(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Keep an earlier run's snapshot, which may be the only copy of its originals."""

    manager = _Manager()
    _hardening_stub(monkeypatch)
    snapshot = tmp_path / "before.json"
    snapshot.write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="Refusing to overwrite existing snapshot"):
        synchronizer.prepare_profiles(manager, apply=True, snapshot=snapshot)

    assert manager.updates == []
    assert snapshot.read_text(encoding="utf-8") == "{}"


def test_profile_plan_writes_nothing_without_apply(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Report the pending guards for every profile without touching ChirpStack."""

    manager = _Manager()
    _hardening_stub(monkeypatch)

    report = synchronizer.prepare_profiles(manager, apply=False, snapshot=tmp_path / "x.json")

    assert report["apply"] is False
    assert manager.updates == []
    assert not (tmp_path / "x.json").exists()
    assert all(profile["updated"] is False for profile in report["profiles"])
    assert all(profile["already_current"] is False for profile in report["profiles"])
