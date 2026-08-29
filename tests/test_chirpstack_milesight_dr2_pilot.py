"""Coverage for Milesight DR2 profile, execution, and ADR-plugin owners."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pytest
from chirpstack_api.api import device_pb2, device_profile_pb2

from dashboard.chirpstack import milesight_dr2_pilot_planning
from dashboard.chirpstack import milesight_dr2_pilot_reporting
from dashboard.chirpstack.milesight_dr2_pilot_execution import apply_dr2_pilot
from dashboard.chirpstack.milesight_dr2_pilot_planning import (
    PILOT_ADR_ALGORITHM_ID,
    PILOT_CANDIDATES,
    PILOT_PROFILE_NAME,
    PILOT_TARGET,
)
from dashboard.chirpstack.milesight_reliability_policy import EM500_CO2_TARGETS, TARGETS


class FakeDR2PilotManager:
    """Keep a complete in-memory fleet and cloned device profiles."""

    source_profile_id = "source-profile"
    pilot_profile_id = "pilot-profile"

    def __init__(self) -> None:
        self.source = device_profile_pb2.DeviceProfile(
            id=self.source_profile_id,
            tenant_id="tenant",
            name="EM500-CO2 shared",
            description="source",
            supports_otaa=True,
            adr_algorithm_id="default",
            payload_codec_script="function decodeUplink() {}",
        )
        self.devices = {
            target.name: device_pb2.Device(
                dev_eui=target.dev_eui,
                name=target.name,
                application_id="application",
                device_profile_id=(
                    self.source_profile_id
                    if target in EM500_CO2_TARGETS
                    else "pressure-profile"
                ),
                join_eui="24e124c0002a0001",
            )
            for target in TARGETS
        }
        self.profiles = {
            self.source_profile_id: self.source,
            "pressure-profile": device_profile_pb2.DeviceProfile(
                id="pressure-profile",
                tenant_id="tenant",
                name="EM500-PP",
                supports_otaa=True,
                adr_algorithm_id="default",
            ),
        }
        self.created = 0
        self.deleted: list[str] = []
        self.updated: list[str] = []
        self.updated_profiles: list[str] = []
        self.fail_verification_after_update = False

    def inventory(self, expected_devices: dict[str, str]):
        """Return fresh protobuf copies for the exact requested fleet."""
        assert expected_devices == {target.name: target.dev_eui for target in TARGETS}
        result = {}
        for name in expected_devices:
            cloned = device_pb2.Device()
            device = self.devices[name]
            cloned.CopyFrom(device)
            result[name] = cloned
        return result

    def queue_count(self, dev_eui: str) -> int:
        """Report empty queues."""
        if self.fail_verification_after_update and self.updated:
            return 1
        return 0

    def get_profile(self, profile_id: str):
        """Return a fresh profile copy."""
        cloned = device_profile_pb2.DeviceProfile()
        cloned.CopyFrom(self.profiles[profile_id])
        return cloned

    def named_profiles(self, name: str):
        """Return exact-name profile copies."""
        return [
            self.get_profile(profile_id)
            for profile_id, profile in self.profiles.items()
            if profile.name == name
        ]

    def adr_algorithms(self) -> dict[str, str]:
        """Expose the registered custom pilot algorithm."""
        return {PILOT_ADR_ALGORITHM_ID: "Default ADR with DR2 ceiling"}

    def create_profile(self, profile) -> str:
        """Create the deterministic pilot profile."""
        cloned = device_profile_pb2.DeviceProfile()
        cloned.CopyFrom(profile)
        cloned.id = self.pilot_profile_id
        self.profiles[self.pilot_profile_id] = cloned
        self.created += 1
        return self.pilot_profile_id

    def update_device(self, device) -> None:
        """Persist a fresh device copy."""
        cloned = device_pb2.Device()
        cloned.CopyFrom(device)
        self.devices[device.name] = cloned
        self.updated.append(device.name)

    def delete_profile(self, profile_id: str) -> None:
        """Remove a newly created profile during guarded rollback."""
        del self.profiles[profile_id]
        self.deleted.append(profile_id)

    def update_profile(self, profile) -> None:
        """Persist a fresh profile copy."""
        cloned = device_profile_pb2.DeviceProfile()
        cloned.CopyFrom(profile)
        self.profiles[profile.id] = cloned
        self.updated_profiles.append(profile.id)


def test_dr2_pilot_reporting_is_absent_from_the_planning_surface() -> None:
    """Keep stable evidence construction at its direct owner without forwarding."""
    assert milesight_dr2_pilot_reporting.__all__ == ["build_pilot_report"]
    assert "pilot_report" not in milesight_dr2_pilot_planning.__all__
    assert not hasattr(milesight_dr2_pilot_planning, "pilot_report")
    assert not hasattr(milesight_dr2_pilot_planning, "build_pilot_report")


def test_dr2_pilot_clones_profile_and_changes_only_unit_5() -> None:
    """Constrain unit 5 without penalizing the seven devices on the shared profile."""
    manager = FakeDR2PilotManager()

    report = apply_dr2_pilot(manager, apply=True)  # type: ignore[arg-type]

    assert report["pilot_profile_name"] == PILOT_PROFILE_NAME
    assert report["dr_ceiling"] == {"source": "adr_algorithm", "max_dr": 2}
    assert report["inherited_supported_uplink_data_rates"] == []
    assert report["profile_created"] is True
    assert report["device_updated"] is True
    assert manager.updated == [PILOT_TARGET.name]
    assert manager.devices[PILOT_TARGET.name].device_profile_id == manager.pilot_profile_id
    assert {
        manager.devices[target.name].device_profile_id
        for target in TARGETS
        if target in EM500_CO2_TARGETS and target != PILOT_TARGET
    } == {manager.source_profile_id}
    pilot = manager.profiles[manager.pilot_profile_id]
    assert list(pilot.supported_uplink_data_rates) == list(
        manager.source.supported_uplink_data_rates
    )
    assert pilot.adr_algorithm_id == PILOT_ADR_ALGORITHM_ID
    assert pilot.payload_codec_script == manager.source.payload_codec_script

    repeated = apply_dr2_pilot(manager, apply=True)  # type: ignore[arg-type]

    assert repeated["profile_created"] is False
    assert repeated["device_updated"] is False
    assert manager.created == 1
    assert manager.updated == [PILOT_TARGET.name]


def test_dr2_pilot_can_extend_only_to_allowlisted_weak_nodes() -> None:
    """Reuse one verified profile for units 6 and 8 without changing other peers."""
    manager = FakeDR2PilotManager()
    apply_dr2_pilot(manager, apply=True)  # type: ignore[arg-type]
    extension = tuple(item for item in PILOT_CANDIDATES if item != PILOT_TARGET)

    report = apply_dr2_pilot(  # type: ignore[arg-type]
        manager,
        apply=True,
        targets=extension,
    )

    assert report["profile_created"] is False
    assert report["updated_devices"] == [item.name for item in extension]
    assert manager.created == 1
    assert manager.updated == [item.name for item in PILOT_CANDIDATES]
    assert {manager.devices[item.name].device_profile_id for item in PILOT_CANDIDATES} == {
        manager.pilot_profile_id
    }
    assert {
        manager.devices[target.name].device_profile_id
        for target in TARGETS
        if target in EM500_CO2_TARGETS and target not in PILOT_CANDIDATES
    } == {manager.source_profile_id}

    with pytest.raises(ValueError, match="limited to"):
        apply_dr2_pilot(  # type: ignore[arg-type]
            manager,
            apply=False,
            targets=(TARGETS[0],),
        )


def test_dr2_pilot_reconciles_an_outdated_profile_before_reuse() -> None:
    """Refresh a stale clone while keeping the ADR plugin as its only rate constraint."""
    manager = FakeDR2PilotManager()
    apply_dr2_pilot(manager, apply=True)  # type: ignore[arg-type]
    manager.source.measurements["temperature"].name = "Temperature"
    manager.source.measurements["history_1_temperature"].name = "History temperature"
    manager.profiles[manager.pilot_profile_id].supported_uplink_data_rates.extend([0, 1, 2])

    planned = apply_dr2_pilot(manager, apply=False)  # type: ignore[arg-type]
    assert planned["profile_reconciliation_required"] is True
    assert planned["profile_reconciliation_fields"] == [
        "measurements",
        "supported_uplink_data_rates",
    ]

    report = apply_dr2_pilot(manager, apply=True)  # type: ignore[arg-type]

    assert report["profile_reconciled"] is True
    assert report["profile_restored"] is False
    assert report["device_updated"] is False
    assert manager.updated_profiles == [manager.pilot_profile_id]
    pilot = manager.profiles[manager.pilot_profile_id]
    assert list(pilot.supported_uplink_data_rates) == []
    assert set(pilot.measurements) == {"temperature", "history_1_temperature"}


def test_dr2_pilot_rolls_back_profile_and_device_after_failed_verification() -> None:
    """Restore the source assignment and remove a new profile after a failed proof."""
    manager = FakeDR2PilotManager()
    manager.fail_verification_after_update = True

    with pytest.raises(ValueError, match="queue non-empty"):
        apply_dr2_pilot(manager, apply=True)  # type: ignore[arg-type]

    assert manager.devices[PILOT_TARGET.name].device_profile_id == manager.source_profile_id
    assert manager.pilot_profile_id not in manager.profiles
    assert manager.deleted == [manager.pilot_profile_id]


def test_dr2_pilot_restores_a_reconciled_profile_after_failed_extension() -> None:
    """Restore both selected devices and a stale existing profile after failed proof."""
    manager = FakeDR2PilotManager()
    apply_dr2_pilot(manager, apply=True)  # type: ignore[arg-type]
    original_pilot = manager.get_profile(manager.pilot_profile_id)
    manager.source.measurements["history_1_temperature"].name = "History temperature"
    manager.updated.clear()
    manager.fail_verification_after_update = True
    extension = tuple(item for item in PILOT_CANDIDATES if item != PILOT_TARGET)

    with pytest.raises(ValueError, match="queue non-empty"):
        apply_dr2_pilot(  # type: ignore[arg-type]
            manager,
            apply=True,
            targets=extension,
        )

    assert all(
        manager.devices[item.name].device_profile_id == manager.source_profile_id
        for item in extension
    )
    assert manager.profiles[manager.pilot_profile_id].SerializeToString(
        deterministic=True
    ) == original_pilot.SerializeToString(deterministic=True)
    assert manager.updated_profiles == [manager.pilot_profile_id, manager.pilot_profile_id]


def test_custom_adr_plugin_caps_only_adr_enabled_requests_at_dr2() -> None:
    """Execute the deployed module contract instead of trusting its source text."""
    plugin = Path("dashboard/chirpstack/adr_plugins/default_dr2_cap.js")
    assert "Re-audit the complete algorithm" in plugin.read_text(encoding="utf-8")
    runner = """
import fs from 'node:fs';
const source = fs.readFileSync(process.argv[1], 'utf8');
const url = 'data:text/javascript;base64,' + Buffer.from(source).toString('base64');
const plugin = await import(url);
const req = JSON.parse(fs.readFileSync(0, 'utf8'));
const result = {id: plugin.id(), name: plugin.name(), result: plugin.handle(req)};
process.stdout.write(JSON.stringify(result));
"""
    request = {
        "adr": True,
        "dr": 3,
        "txPowerIndex": 8,
        "nbTrans": 2,
        "maxTxPowerIndex": 14,
        "requiredSnrForDr": -7.5,
        "installationMargin": 10,
        "maxDr": 4,
        "uplinkHistory": [],
    }

    def run(adr: bool) -> dict[str, object]:
        request["adr"] = adr
        completed = subprocess.run(
            ["node", "--input-type=module", "-e", runner, str(plugin)],
            input=json.dumps(request),
            text=True,
            capture_output=True,
            check=True,
        )
        return json.loads(completed.stdout)

    capped = run(True)
    assert capped["id"] == PILOT_ADR_ALGORITHM_ID
    assert capped["result"] == {"dr": 2, "txPowerIndex": 8, "nbTrans": 1}
    assert run(False)["result"] == {"dr": 3, "txPowerIndex": 8, "nbTrans": 2}
