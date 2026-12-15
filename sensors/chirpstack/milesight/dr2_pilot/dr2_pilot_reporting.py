"""Build stable evidence for a validated Milesight DR2 pilot plan."""

from __future__ import annotations

from typing import Any

from sensors.chirpstack.milesight.dr2_pilot.dr2_pilot_planning import (
    DR2PilotPlan as _DR2PilotPlan,
)
from sensors.chirpstack.milesight.dr2_pilot.dr2_pilot_planning import (
    PILOT_ADR_ALGORITHM_ID as _PILOT_ADR_ALGORITHM_ID,
)
from sensors.chirpstack.milesight.dr2_pilot.dr2_pilot_planning import (
    PILOT_PROFILE_NAME as _PILOT_PROFILE_NAME,
)


def build_pilot_report(
    plan: _DR2PilotPlan,
    *,
    apply: bool,
    recorded_at: str,
) -> dict[str, Any]:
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
        "pilot_profile_name": _PILOT_PROFILE_NAME,
        "source_adr_algorithm_id": plan.source_profile.adr_algorithm_id,
        "adr_algorithm_id": _PILOT_ADR_ALGORITHM_ID,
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


__all__ = ["build_pilot_report"]
