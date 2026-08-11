#!/usr/bin/env python3
"""Coordinate guarded Milesight reliability operations from the command line.

The command selects targets and composes the direct ChirpStack resource manager with
the DR2 pilot or device-feature owner. Those modules expose the programmatic APIs; this
module intentionally remains a package-entrypoint coordinator.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

import grpc

from dashboard.chirpstack import (
    device_management,
    milesight_dr2_pilot_execution,
    milesight_dr2_pilot_planning,
    milesight_reliability_policy,
    milesight_reliability_rollout,
)
from dashboard.chirpstack.client import load_settings
from scripts.json_helpers import write_json


def _operation_succeeded(report: dict[str, Any]) -> bool:
    """Return whether a live operation met its complete proof contract.

    Args:
        report: DR2 pilot or feature-rollout report.

    Returns:
        ``True`` for dry runs and fully verified applied operations.
    """

    if not report["apply"]:
        return True
    if report["operation"] == "unit-5-dr2-adr-pilot":
        return bool(report.get("applied_at"))
    return report.get("successful_targets") == report.get("target_count")


def main() -> int:
    """Run a dry-run plan or an explicitly reported Milesight mutation.

    Returns:
        Process exit status: zero for a valid plan or complete proof, one for a failed
        operation or incomplete applied result.
    """

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "operation",
        choices=(
            "dr2-pilot",
            *milesight_reliability_policy.FEATURE_COMMANDS,
        ),
    )
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--capture-timeout", type=float, default=900)
    parser.add_argument(
        "--target",
        action="append",
        choices=[item.name for item in milesight_reliability_policy.TARGETS],
        help="Limit an operation to an exact device name; may be repeated",
    )
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.capture_timeout <= 0:
        parser.error("--capture-timeout must be positive")
    if args.apply and args.report is None:
        parser.error("--report is required with --apply")
    try:
        settings = load_settings(args.env_file)
        manager = device_management.ChirpStackDeviceManager(settings)
        if args.operation == "dr2-pilot":
            selected_names = set(
                args.target or (milesight_dr2_pilot_planning.PILOT_TARGET.name,)
            )
            targets = tuple(
                item
                for item in milesight_reliability_policy.TARGETS
                if item.name in selected_names
            )
            report = milesight_dr2_pilot_execution.apply_dr2_pilot(
                manager,
                apply=args.apply,
                targets=targets,
            )
        else:
            selected_names = set(args.target or ())
            targets = tuple(
                item
                for item in milesight_reliability_policy.TARGETS
                if not selected_names or item.name in selected_names
            )
            report = milesight_reliability_rollout.apply_fleet_feature(
                settings=settings,
                manager=manager,
                feature=args.operation,
                apply=args.apply,
                capture_timeout=args.capture_timeout,
                targets=targets,
            )
    except (grpc.RpcError, OSError, ValueError) as error:
        print(f"Milesight reliability operation failed: {error}", file=sys.stderr)
        return 1
    if args.report is not None:
        write_json(args.report, report, create_parents=True, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if _operation_succeeded(report) else 1


if __name__ == "__main__":
    raise SystemExit(main())
