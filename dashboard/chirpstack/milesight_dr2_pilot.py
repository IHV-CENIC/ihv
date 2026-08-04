"""Plan and apply the isolated Milesight EM500-CO2 DR2 ADR pilot.

The pilot owner validates the complete active fleet, clones the shared source profile,
changes only allowlisted weak nodes, verifies the persisted result, and rolls back partial
mutations. Generic ChirpStack access and device-side setting delivery remain separate.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import grpc
from chirpstack_api.api import device_pb2, device_profile_pb2

from dashboard.chirpstack.device_management import ChirpStackDeviceManager
from dashboard.chirpstack.milesight_reliability_features import (
    TARGETS,
    MilesightTarget,
)


PILOT_TARGET = next(item for item in TARGETS if item.name.endswith("-5"))
PILOT_CANDIDATES = tuple(item for item in TARGETS if item.name.endswith(("-5", "-6", "-8")))
PILOT_PROFILE_NAME = "EM500-CO2 - DR0-DR2 ADR pilot"
PILOT_PROFILE_DESCRIPTION = (
    "EM500-CO2 default ADR clone capped at US915 DR2 for the unit 5 RF pilot."
)
PILOT_ADR_ALGORITHM_ID = "default_dr2_cap"


def _utc_now() -> str:
    """Return the current UTC time in the report timestamp format."""

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _pilot_clone(
    source: device_profile_pb2.DeviceProfile,
    *,
    profile_id: str = "",
) -> device_profile_pb2.DeviceProfile:
    """Build the exact isolated DR2 profile from a complete source profile.

    Args:
        source: Shared EM500-CO2 source profile to clone.
        profile_id: Existing pilot identifier when validating a persisted profile.

    Returns:
        Complete pilot profile with only its identity and ADR algorithm changed.
    """

    pilot = device_profile_pb2.DeviceProfile()
    pilot.CopyFrom(source)
    pilot.id = profile_id
    pilot.name = PILOT_PROFILE_NAME
    pilot.description = PILOT_PROFILE_DESCRIPTION
    pilot.adr_algorithm_id = PILOT_ADR_ALGORITHM_ID
    return pilot


def _require_matching_profile(
    source: device_profile_pb2.DeviceProfile,
    pilot: device_profile_pb2.DeviceProfile,
) -> None:
    """Reject a same-named profile with any divergent contract field.

    Args:
        source: Current shared EM500-CO2 source profile.
        pilot: Existing or newly persisted pilot profile.

    Raises:
        ValueError: If the deterministic complete profile differs from the required clone.
    """

    expected = _pilot_clone(source, profile_id=pilot.id)
    if expected.SerializeToString(deterministic=True) != pilot.SerializeToString(
        deterministic=True
    ):
        raise ValueError(f"Existing profile does not match required contract: {pilot.name}")


def apply_dr2_pilot(
    manager: ChirpStackDeviceManager,
    *,
    apply: bool,
    targets: tuple[MilesightTarget, ...] = (PILOT_TARGET,),
) -> dict[str, Any]:
    """Plan or apply the weak-node profile without changing unselected peers.

    Args:
        manager: Direct device/profile resource owner.
        apply: Whether to create the profile and update selected devices after preflight.
        targets: Unique subset of units 5, 6, and 8 receiving the pilot profile.

    Returns:
        Preflight, mutation, verification, and rollback evidence for the operation.

    Raises:
        ValueError: If targets, profiles, algorithms, assignments, or queues violate the
            guarded pilot contract.
        grpc.RpcError: If ChirpStack access or mutation fails after any required rollback.
    """

    expected_devices = {item.name: item.dev_eui for item in TARGETS}
    inventory = manager.inventory(expected_devices)
    co2_names = [item.name for item in TARGETS if item.family == "em500-co2"]
    candidate_names = {item.name for item in PILOT_CANDIDATES}
    target_names = [item.name for item in targets]
    if not target_names or len(target_names) != len(set(target_names)):
        raise ValueError("At least one unique DR2 pilot target is required")
    if any(name not in candidate_names for name in target_names):
        raise ValueError("DR2 pilot targets are limited to EM500-CO2 units 5, 6, and 8")
    existing = manager.named_profiles(PILOT_PROFILE_NAME)
    if len(existing) > 1:
        raise ValueError(f"Multiple profiles are named {PILOT_PROFILE_NAME}")
    pilot_profile_id = existing[0].id if existing else None
    source_profile_ids = {inventory[name].device_profile_id for name in co2_names}
    source_profile_ids.discard(pilot_profile_id)
    if len(source_profile_ids) != 1:
        raise ValueError("EM500-CO2 devices do not have one identifiable source profile")
    source_profile_id = source_profile_ids.pop()
    source = manager.get_profile(source_profile_id)
    if not source.supports_otaa or not source.adr_algorithm_id:
        raise ValueError("Source profile must retain OTAA and an ADR algorithm")
    algorithms = manager.adr_algorithms()
    if PILOT_ADR_ALGORITHM_ID not in algorithms:
        raise ValueError(f"ADR algorithm is not registered: {PILOT_ADR_ALGORITHM_ID}")
    if existing:
        pilot = existing[0]
        _require_matching_profile(source, pilot)
    else:
        pilot = _pilot_clone(source)
    valid_profile_ids = {source_profile_id, pilot_profile_id}
    if any(inventory[name].device_profile_id not in valid_profile_ids for name in co2_names):
        raise ValueError("An EM500-CO2 device is assigned to an unexpected profile")
    queues_before = {name: manager.queue_count(inventory[name].dev_eui) for name in co2_names}
    if any(queues_before.values()):
        raise ValueError("At least one EM500-CO2 downlink queue is not empty")
    report: dict[str, Any] = {
        "schema_version": 1,
        "operation": "unit-5-dr2-adr-pilot",
        "apply": apply,
        "recorded_at": _utc_now(),
        "devices": [{"name": target.name, "dev_eui": target.dev_eui} for target in targets],
        "source_profile_id": source_profile_id,
        "source_profile_name": source.name,
        "pilot_profile_id": pilot_profile_id,
        "pilot_profile_name": PILOT_PROFILE_NAME,
        "source_adr_algorithm_id": source.adr_algorithm_id,
        "adr_algorithm_id": PILOT_ADR_ALGORITHM_ID,
        "adr_algorithm_name": algorithms[PILOT_ADR_ALGORITHM_ID],
        "dr_ceiling": {"source": "adr_algorithm", "max_dr": 2},
        "inherited_supported_uplink_data_rates": list(source.supported_uplink_data_rates),
        "queues_before": queues_before,
        "profile_created": False,
        "device_updated": False,
        "updated_devices": [],
        "rollback_performed": False,
    }
    if len(targets) == 1:
        report["device"] = report["devices"][0]
    if not apply:
        return report
    created_profile_id: str | None = None
    if pilot_profile_id is None:
        pilot_profile_id = manager.create_profile(pilot)
        created_profile_id = pilot_profile_id
        report["pilot_profile_id"] = pilot_profile_id
        report["profile_created"] = True
        try:
            _require_matching_profile(source, manager.get_profile(pilot_profile_id))
        except (grpc.RpcError, ValueError):
            manager.delete_profile(pilot_profile_id)
            report["created_profile_removed"] = True
            raise
    originals: dict[str, device_pb2.Device] = {}
    original_profile_ids = {name: inventory[name].device_profile_id for name in co2_names}
    changed_names: list[str] = []
    for name in target_names:
        original = device_pb2.Device()
        original.CopyFrom(inventory[name])
        originals[name] = original
    try:
        for name in target_names:
            if inventory[name].device_profile_id == pilot_profile_id:
                continue
            updated = device_pb2.Device()
            updated.CopyFrom(inventory[name])
            updated.device_profile_id = pilot_profile_id
            manager.update_device(updated)
            changed_names.append(name)
        report["device_updated"] = bool(changed_names)
        report["updated_devices"] = changed_names
        verified = manager.inventory(expected_devices)
        if any(verified[name].device_profile_id != pilot_profile_id for name in target_names):
            raise ValueError("A pilot device profile assignment did not persist")
        if any(
            verified[name].device_profile_id != original_profile_ids[name]
            for name in co2_names
            if name not in target_names
        ):
            raise ValueError("An unselected EM500-CO2 profile changed unexpectedly")
        _require_matching_profile(source, manager.get_profile(pilot_profile_id))
        queues_after = {
            name: manager.queue_count(verified[name].dev_eui) for name in co2_names
        }
        if any(queues_after.values()):
            raise ValueError("Profile apply left an EM500-CO2 queue non-empty")
        report["queues_after"] = queues_after
        report["applied_at"] = _utc_now()
        report["evaluate_after"] = (
            datetime.fromtimestamp(
                datetime.now(timezone.utc).timestamp() + 24 * 60 * 60,
                tz=timezone.utc,
            )
            .isoformat()
            .replace("+00:00", "Z")
        )
    except (grpc.RpcError, ValueError):
        for name in reversed(changed_names):
            manager.update_device(originals[name])
            report["rollback_performed"] = True
        if created_profile_id is not None:
            manager.delete_profile(created_profile_id)
            report["created_profile_removed"] = True
        raise
    return report


__all__ = [
    "PILOT_ADR_ALGORITHM_ID",
    "PILOT_CANDIDATES",
    "PILOT_PROFILE_NAME",
    "PILOT_TARGET",
    "apply_dr2_pilot",
]
