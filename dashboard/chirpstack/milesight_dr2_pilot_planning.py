"""Plan the isolated Milesight EM500-CO2 DR2 ADR pilot.

This read-only owner validates the complete active fleet, profile contract, ADR algorithm,
target allowlist, and empty queues. It returns a typed plan that the guarded execution owner
can apply without repeating policy decisions or resource discovery.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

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
    "EM500-CO2 default ADR clone capped at US915 DR2 for the weak-node RF pilot."
)
PILOT_ADR_ALGORITHM_ID = "default_dr2_cap"


@dataclass(frozen=True)
class DR2PilotPlan:
    """Hold validated fleet state required for one DR2 pilot transaction.

    Attributes:
        targets: Allowlisted devices selected for this operation.
        expected_devices: Complete active fleet name-to-DevEUI contract.
        inventory: Complete preflight device resources keyed by display name.
        co2_names: All EM500-CO2 device names in fleet order.
        target_names: Selected pilot device names in request order.
        source_profile_id: Shared EM500-CO2 profile identifier.
        source_profile: Complete shared profile used as the clone source.
        pilot_profile_id: Existing pilot profile identifier, if already present.
        persisted_pilot_profile: Existing complete pilot profile before reconciliation.
        pilot_profile: Required complete pilot profile, with an empty ID when not yet created.
        profile_difference_fields: Persisted fields that differ from the required clone.
        adr_algorithm_name: Display name of the registered capped ADR algorithm.
        queues_before: Preflight downlink queue sizes for every EM500-CO2 device.
    """

    targets: tuple[MilesightTarget, ...]
    expected_devices: dict[str, str]
    inventory: dict[str, device_pb2.Device]
    co2_names: tuple[str, ...]
    target_names: tuple[str, ...]
    source_profile_id: str
    source_profile: device_profile_pb2.DeviceProfile
    pilot_profile_id: str | None
    persisted_pilot_profile: device_profile_pb2.DeviceProfile | None
    pilot_profile: device_profile_pb2.DeviceProfile
    profile_difference_fields: tuple[str, ...]
    adr_algorithm_name: str
    queues_before: dict[str, int]


def _required_pilot_profile(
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


def require_matching_profile(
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

    expected = _required_pilot_profile(source, profile_id=pilot.id)
    if expected.SerializeToString(deterministic=True) != pilot.SerializeToString(
        deterministic=True
    ):
        raise ValueError(f"Existing profile does not match required contract: {pilot.name}")


def _profile_difference_fields(
    expected: device_profile_pb2.DeviceProfile,
    actual: device_profile_pb2.DeviceProfile,
) -> tuple[str, ...]:
    """Return deterministic field names that require profile reconciliation."""

    return tuple(
        field.name
        for field in expected.DESCRIPTOR.fields
        if getattr(expected, field.name) != getattr(actual, field.name)
    )


def _validated_target_names(targets: tuple[MilesightTarget, ...]) -> tuple[str, ...]:
    """Return unique allowlisted target names or reject the request."""

    target_names = tuple(item.name for item in targets)
    if not target_names or len(target_names) != len(set(target_names)):
        raise ValueError("At least one unique DR2 pilot target is required")
    candidate_names = {item.name for item in PILOT_CANDIDATES}
    if any(name not in candidate_names for name in target_names):
        raise ValueError("DR2 pilot targets are limited to EM500-CO2 units 5, 6, and 8")
    return target_names


def _source_profile_id(
    inventory: dict[str, device_pb2.Device],
    co2_names: tuple[str, ...],
    pilot_profile_id: str | None,
) -> str:
    """Return the single shared source profile after excluding the pilot profile."""

    source_profile_ids = {inventory[name].device_profile_id for name in co2_names}
    source_profile_ids.discard(pilot_profile_id)
    if len(source_profile_ids) != 1:
        raise ValueError("EM500-CO2 devices do not have one identifiable source profile")
    return source_profile_ids.pop()


def _require_valid_assignments(
    inventory: dict[str, device_pb2.Device],
    co2_names: tuple[str, ...],
    *,
    source_profile_id: str,
    pilot_profile_id: str | None,
) -> None:
    """Reject EM500-CO2 assignments outside the source and pilot profiles."""

    valid_profile_ids = {source_profile_id, pilot_profile_id}
    if any(inventory[name].device_profile_id not in valid_profile_ids for name in co2_names):
        raise ValueError("An EM500-CO2 device is assigned to an unexpected profile")


def plan_dr2_pilot(
    manager: ChirpStackDeviceManager,
    *,
    targets: tuple[MilesightTarget, ...] = (PILOT_TARGET,),
) -> DR2PilotPlan:
    """Validate current fleet state and return a read-only DR2 pilot plan.

    Args:
        manager: Direct ChirpStack device/profile resource owner.
        targets: Unique subset of units 5, 6, and 8 receiving the pilot profile.

    Returns:
        Typed preflight plan containing complete resources and verified queue state.

    Raises:
        ValueError: If targets, profiles, algorithms, assignments, or queues violate the
            guarded pilot contract.
    """

    target_names = _validated_target_names(targets)
    expected_devices = {item.name: item.dev_eui for item in TARGETS}
    inventory = manager.inventory(expected_devices)
    co2_names = tuple(item.name for item in TARGETS if item.family == "em500-co2")
    existing = manager.named_profiles(PILOT_PROFILE_NAME)
    if len(existing) > 1:
        raise ValueError(f"Multiple profiles are named {PILOT_PROFILE_NAME}")
    pilot_profile_id = existing[0].id if existing else None
    source_profile_id = _source_profile_id(inventory, co2_names, pilot_profile_id)
    source_profile = manager.get_profile(source_profile_id)
    if not source_profile.supports_otaa or not source_profile.adr_algorithm_id:
        raise ValueError("Source profile must retain OTAA and an ADR algorithm")
    algorithms = manager.adr_algorithms()
    if PILOT_ADR_ALGORITHM_ID not in algorithms:
        raise ValueError(f"ADR algorithm is not registered: {PILOT_ADR_ALGORITHM_ID}")
    persisted_pilot_profile = existing[0] if existing else None
    pilot_profile = _required_pilot_profile(
        source_profile,
        profile_id=pilot_profile_id or "",
    )
    profile_difference_fields = (
        _profile_difference_fields(pilot_profile, persisted_pilot_profile)
        if persisted_pilot_profile is not None
        else ()
    )
    _require_valid_assignments(
        inventory,
        co2_names,
        source_profile_id=source_profile_id,
        pilot_profile_id=pilot_profile_id,
    )
    queues_before = {name: manager.queue_count(inventory[name].dev_eui) for name in co2_names}
    if any(queues_before.values()):
        raise ValueError("At least one EM500-CO2 downlink queue is not empty")
    return DR2PilotPlan(
        targets=targets,
        expected_devices=expected_devices,
        inventory=inventory,
        co2_names=co2_names,
        target_names=target_names,
        source_profile_id=source_profile_id,
        source_profile=source_profile,
        pilot_profile_id=pilot_profile_id,
        persisted_pilot_profile=persisted_pilot_profile,
        pilot_profile=pilot_profile,
        profile_difference_fields=profile_difference_fields,
        adr_algorithm_name=algorithms[PILOT_ADR_ALGORITHM_ID],
        queues_before=queues_before,
    )


def pilot_report(plan: DR2PilotPlan, *, apply: bool, recorded_at: str) -> dict[str, Any]:
    """Build the stable preflight report for a validated pilot plan.

    Args:
        plan: Validated read-only pilot plan.
        apply: Whether the execution owner will mutate ChirpStack.
        recorded_at: UTC timestamp for the report.

    Returns:
        Stable report schema populated through the preflight phase.
    """

    devices = [{"name": target.name, "dev_eui": target.dev_eui} for target in plan.targets]
    report: dict[str, Any] = {
        "schema_version": 1,
        "operation": "unit-5-dr2-adr-pilot",
        "apply": apply,
        "recorded_at": recorded_at,
        "devices": devices,
        "source_profile_id": plan.source_profile_id,
        "source_profile_name": plan.source_profile.name,
        "pilot_profile_id": plan.pilot_profile_id,
        "pilot_profile_name": PILOT_PROFILE_NAME,
        "source_adr_algorithm_id": plan.source_profile.adr_algorithm_id,
        "adr_algorithm_id": PILOT_ADR_ALGORITHM_ID,
        "adr_algorithm_name": plan.adr_algorithm_name,
        "dr_ceiling": {"source": "adr_algorithm", "max_dr": 2},
        "inherited_supported_uplink_data_rates": list(
            plan.source_profile.supported_uplink_data_rates
        ),
        "queues_before": plan.queues_before,
        "profile_created": False,
        "profile_reconciliation_required": bool(plan.profile_difference_fields),
        "profile_reconciliation_fields": list(plan.profile_difference_fields),
        "profile_reconciled": False,
        "profile_restored": False,
        "device_updated": False,
        "updated_devices": [],
        "rollback_performed": False,
    }
    if len(devices) == 1:
        report["device"] = devices[0]
    return report


__all__ = [
    "DR2PilotPlan",
    "PILOT_ADR_ALGORITHM_ID",
    "PILOT_CANDIDATES",
    "PILOT_PROFILE_NAME",
    "PILOT_TARGET",
    "pilot_report",
    "plan_dr2_pilot",
    "require_matching_profile",
]
