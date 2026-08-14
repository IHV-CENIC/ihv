"""Execute and verify a validated Milesight DR2 pilot transaction.

This guarded mutation owner creates or transactionally reconciles the isolated profile,
updates only selected devices, verifies the complete persisted fleet, and rolls back partial
changes. Read-only fleet discovery and pilot policy belong to
:mod:`milesight_dr2_pilot_planning`, while stable evidence construction belongs to
:mod:`milesight_dr2_pilot_reporting`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import grpc
from chirpstack_api.api import device_pb2, device_profile_pb2

from dashboard.chirpstack.device_management import ChirpStackDeviceManager
from dashboard.chirpstack.milesight_dr2_pilot_planning import (
    DR2PilotPlan,
    PILOT_TARGET,
    plan_dr2_pilot,
    require_matching_profile,
)
from dashboard.chirpstack.milesight_dr2_pilot_reporting import build_pilot_report
from dashboard.chirpstack.milesight_reliability_policy import MilesightTarget


def _utc_now() -> str:
    """Return the current UTC time in the report timestamp format."""

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _ensure_pilot_profile(
    manager: ChirpStackDeviceManager,
    plan: DR2PilotPlan,
    report: dict[str, Any],
) -> tuple[str, str | None, device_profile_pb2.DeviceProfile | None]:
    """Create or reconcile the pilot profile and retain its rollback state."""

    if plan.pilot_profile_id is not None:
        original = plan.persisted_pilot_profile
        if original is None:
            raise ValueError("Existing pilot profile is missing its rollback snapshot")
        if not plan.profile_difference_fields:
            return plan.pilot_profile_id, None, None
        try:
            manager.update_profile(plan.pilot_profile)
            require_matching_profile(
                plan.source_profile,
                manager.get_profile(plan.pilot_profile_id),
            )
        except (grpc.RpcError, ValueError):
            manager.update_profile(original)
            report["profile_restored"] = True
            report["rollback_performed"] = True
            raise
        report["profile_reconciled"] = True
        return plan.pilot_profile_id, None, original
    pilot_profile_id = manager.create_profile(plan.pilot_profile)
    report["pilot_profile_id"] = pilot_profile_id
    report["profile_created"] = True
    try:
        require_matching_profile(
            plan.source_profile,
            manager.get_profile(pilot_profile_id),
        )
    except (grpc.RpcError, ValueError):
        manager.delete_profile(pilot_profile_id)
        report["created_profile_removed"] = True
        raise
    return pilot_profile_id, pilot_profile_id, None


def _original_target_devices(plan: DR2PilotPlan) -> dict[str, device_pb2.Device]:
    """Clone selected devices so rollback never depends on mutated resources."""

    originals: dict[str, device_pb2.Device] = {}
    for name in plan.target_names:
        original = device_pb2.Device()
        original.CopyFrom(plan.inventory[name])
        originals[name] = original
    return originals


def _assign_pilot_profile(
    manager: ChirpStackDeviceManager,
    plan: DR2PilotPlan,
    pilot_profile_id: str,
    changed_names: list[str],
) -> None:
    """Assign the pilot profile to selected devices and retain mutation order."""

    for name in plan.target_names:
        if plan.inventory[name].device_profile_id == pilot_profile_id:
            continue
        updated = device_pb2.Device()
        updated.CopyFrom(plan.inventory[name])
        updated.device_profile_id = pilot_profile_id
        manager.update_device(updated)
        changed_names.append(name)


def _verify_applied_pilot(
    manager: ChirpStackDeviceManager,
    plan: DR2PilotPlan,
    pilot_profile_id: str,
) -> dict[str, int]:
    """Verify selected assignments, untouched peers, profile fields, and empty queues."""

    verified = manager.inventory(plan.expected_devices)
    if any(verified[name].device_profile_id != pilot_profile_id for name in plan.target_names):
        raise ValueError("A pilot device profile assignment did not persist")
    if any(
        verified[name].device_profile_id != plan.inventory[name].device_profile_id
        for name in plan.co2_names
        if name not in plan.target_names
    ):
        raise ValueError("An unselected EM500-CO2 profile changed unexpectedly")
    require_matching_profile(
        plan.source_profile,
        manager.get_profile(pilot_profile_id),
    )
    queues_after = {
        name: manager.queue_count(verified[name].dev_eui) for name in plan.co2_names
    }
    if any(queues_after.values()):
        raise ValueError("Profile apply left an EM500-CO2 queue non-empty")
    return queues_after


def _rollback_pilot(
    manager: ChirpStackDeviceManager,
    originals: dict[str, device_pb2.Device],
    changed_names: list[str],
    created_profile_id: str | None,
    original_pilot_profile: device_profile_pb2.DeviceProfile | None,
    report: dict[str, Any],
) -> None:
    """Restore changed devices and the pre-operation pilot profile in reverse order."""

    for name in reversed(changed_names):
        manager.update_device(originals[name])
        report["rollback_performed"] = True
    if created_profile_id is not None:
        manager.delete_profile(created_profile_id)
        report["created_profile_removed"] = True
    elif original_pilot_profile is not None:
        manager.update_profile(original_pilot_profile)
        report["profile_restored"] = True
        report["rollback_performed"] = True


def apply_dr2_pilot(
    manager: ChirpStackDeviceManager,
    *,
    apply: bool,
    targets: tuple[MilesightTarget, ...] = (PILOT_TARGET,),
) -> dict[str, Any]:
    """Plan or transactionally apply the weak-node DR2 profile.

    Args:
        manager: Direct ChirpStack device/profile resource owner.
        apply: Whether to create the profile and update selected devices after preflight.
        targets: Unique subset of units 5, 6, and 8 receiving the pilot profile.

    Returns:
        Preflight, mutation, verification, and rollback evidence for the operation.

    Raises:
        ValueError: If preflight or persisted state violates the guarded pilot contract.
        grpc.RpcError: If ChirpStack access or mutation fails after required rollback.
    """

    plan = plan_dr2_pilot(manager, targets=targets)
    report = build_pilot_report(plan, apply=apply, recorded_at=_utc_now())
    if not apply:
        return report
    pilot_profile_id, created_profile_id, original_pilot_profile = _ensure_pilot_profile(
        manager,
        plan,
        report,
    )
    originals = _original_target_devices(plan)
    changed_names: list[str] = []
    try:
        _assign_pilot_profile(
            manager,
            plan,
            pilot_profile_id,
            changed_names,
        )
        report["device_updated"] = bool(changed_names)
        report["updated_devices"] = changed_names
        report["queues_after"] = _verify_applied_pilot(
            manager,
            plan,
            pilot_profile_id,
        )
    except (grpc.RpcError, ValueError):
        _rollback_pilot(
            manager,
            originals,
            changed_names,
            created_profile_id,
            original_pilot_profile,
            report,
        )
        raise
    report["applied_at"] = _utc_now()
    report["evaluate_after"] = (
        datetime.fromtimestamp(
            datetime.now(timezone.utc).timestamp() + 24 * 60 * 60,
            tz=timezone.utc,
        )
        .isoformat()
        .replace("+00:00", "Z")
    )
    return report


__all__ = ["apply_dr2_pilot"]
