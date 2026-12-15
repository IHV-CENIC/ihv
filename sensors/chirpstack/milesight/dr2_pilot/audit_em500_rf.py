#!/usr/bin/env python3
"""Coordinate fixed-pilot and extension EM500-CO2 RF audits.

Shared ThingsBoard window analysis belongs to
:mod:`sensors.chirpstack.milesight.dr2_pilot.em500_rf_window_analysis`; independent
unit-6/unit-8 proof and report ownership belongs to
:mod:`sensors.chirpstack.milesight.dr2_pilot.em500_rf_extension_audit`. This module retains
the original unit-5 pilot policy plus CLI and durable report dispatch.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sensors.chirpstack.milesight.dr2_pilot import em500_rf_extension_audit
from sensors.chirpstack.milesight.dr2_pilot import em500_rf_window_analysis
from sensors.chirpstack.milesight.reliability_policy import EM500_CO2_TARGETS
from sensors.thingsboard.thingsboard_entities import entity_id_from_item
from sensors.thingsboard.thingsboard_device_queries import (
    load_device_snapshot,
)
from common.io.json_helpers import run_json_report_command
from common.values.time_helpers import format_aware_rfc3339
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


PILOT_STARTED_AT = datetime.fromisoformat("2026-08-04T04:19:07.843+00:00")


def audit_rf(
    *,
    thingsboard_config: Path,
    recorded_at: datetime | None = None,
) -> dict[str, Any]:
    """Compare matched pre/post windows and the full available unit-5 pilot window.

    Args:
        thingsboard_config: Authenticated ThingsBoard session configuration.
        recorded_at: Optional deterministic UTC evaluation time.

    Returns:
        Credential-free fleet windows and the unit-5 pilot conclusion.

    Raises:
        OSError: If the ThingsBoard configuration cannot be read.
        ValueError: If timing, device inventory, windows, or telemetry is invalid.
    """

    end = (recorded_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    elapsed = end - PILOT_STARTED_AT
    if elapsed.total_seconds() <= 0:
        raise ValueError("The DR2 pilot has not started")
    matched_duration = min(
        elapsed,
        timedelta(hours=em500_rf_window_analysis.MINIMUM_EVALUATION_HOURS),
    )
    pre_start = PILOT_STARTED_AT - matched_duration
    pre_end = PILOT_STARTED_AT - timedelta(milliseconds=1)
    post_end = PILOT_STARTED_AT + matched_duration
    snapshot = load_device_snapshot(thingsboard_config, page_size=100)
    infos = snapshot.by_name
    devices: list[dict[str, Any]] = []
    for target in EM500_CO2_TARGETS:
        info = infos.get(target.name)
        current_id = entity_id_from_item(info or {})
        if current_id is None:
            raise ValueError(f"ThingsBoard device is missing: {target.name}")
        devices.append(
            {
                "name": target.name,
                "dev_eui": target.dev_eui,
                "pre_matched": em500_rf_window_analysis.collect_rf_window(
                    session=snapshot.session,
                    current_device_id=current_id,
                    start=pre_start,
                    end=pre_end,
                ),
                "post_matched": em500_rf_window_analysis.collect_rf_window(
                    session=snapshot.session,
                    current_device_id=current_id,
                    start=PILOT_STARTED_AT,
                    end=post_end,
                ),
                "post_available": em500_rf_window_analysis.collect_rf_window(
                    session=snapshot.session,
                    current_device_id=current_id,
                    start=PILOT_STARTED_AT,
                    end=end,
                ),
            }
        )
    unit_5 = next(item for item in devices if item["name"].endswith("-5"))
    pre_rate = unit_5["pre_matched"]["loss_rate"]
    post_rate = unit_5["post_matched"]["loss_rate"]
    minimum_complete = elapsed >= timedelta(
        hours=em500_rf_window_analysis.MINIMUM_EVALUATION_HOURS
    )
    improved = pre_rate is not None and post_rate is not None and post_rate < pre_rate
    return {
        "schema_version": 1,
        "operation": "em500-co2-rf-pilot-audit",
        "recorded_at": format_aware_rfc3339(end),
        "pilot_started_at": format_aware_rfc3339(PILOT_STARTED_AT),
        "elapsed_hours": elapsed.total_seconds() / 3600,
        "minimum_evaluation_hours": em500_rf_window_analysis.MINIMUM_EVALUATION_HOURS,
        "minimum_window_complete": minimum_complete,
        "matched_window_hours": matched_duration.total_seconds() / 3600,
        "unit_5_matched_loss_rate_improved": improved,
        "conclusion": ("improved" if minimum_complete and improved else "not-improved")
        if minimum_complete
        else "provisional",
        "devices": devices,
    }


def main() -> int:
    """Run the selected read-only RF comparison and write its report.

    Returns:
        Zero on success or one when report collection fails.
    """

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--thingsboard-config",
        type=Path,
        default=THINGSBOARD_CREDENTIALS_PATH,
    )
    parser.add_argument(
        "--extension-proof",
        type=Path,
        help="Evaluate per-device windows from a confirmed DR2 extension runtime proof",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    def collect_report() -> dict[str, Any]:
        """Delegate to the selected fixed-pilot or extension audit owner."""

        if args.extension_proof is not None:
            return em500_rf_extension_audit.audit_extension_rf(
                thingsboard_config=args.thingsboard_config,
                runtime_proof=args.extension_proof,
            )
        return audit_rf(thingsboard_config=args.thingsboard_config)

    return run_json_report_command(
        collect_report,
        output_path=args.output,
        failure_prefix="EM500 RF audit failed",
    )


__all__ = ["PILOT_STARTED_AT", "audit_rf", "main"]


if __name__ == "__main__":
    raise SystemExit(main())
