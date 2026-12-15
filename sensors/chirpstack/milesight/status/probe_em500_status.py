#!/usr/bin/env python3
"""Plan and execute guarded EM500-CO2 status queries across the active fleet.

This command owns the status query, target selection, fleet concurrency, CLI validation,
and report output. It starts each new query through
:mod:`sensors.chirpstack.downlink_exchange`. Shared stream lifecycle and retained-report resume
behavior live in their direct owner modules.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import grpc

from sensors.chirpstack.milesight.status import em500_status_resume as status_resume
from sensors.chirpstack.milesight.status import em500_status_stream as status_stream
from sensors.chirpstack.client import ChirpStackClient, ChirpStackSettings, load_settings
from sensors.chirpstack.concurrent_targets import collect_target_results
from sensors.chirpstack.downlink_exchange import open_downlink_exchange
from sensors.chirpstack.history_recovery import DownlinkQuery
from sensors.chirpstack.milesight.reliability_policy import (
    EM500_CO2_TARGETS,
    MilesightTarget,
)
from common.io.json_helpers import load_json_object, run_json_report_command
from common.values.time_helpers import format_aware_rfc3339, utc_now_iso


STATUS_QUERY = DownlinkQuery(
    f_port=status_stream.STATUS_RESPONSE_F_PORT,
    payload=bytes.fromhex("ff28ff"),
    maximum_records=0,
)


def probe_device_status(
    *,
    settings: ChirpStackSettings,
    target: MilesightTarget,
    capture_timeout: float,
) -> dict[str, Any]:
    """Request one device's current status without changing its configuration.

    Args:
        settings: Authenticated ChirpStack endpoint and tenant configuration.
        target: Exact allowlisted EM500-CO2 device to query.
        capture_timeout: Maximum event-stream duration in seconds.

    Returns:
        Queue-correlated status response and delivery evidence.

    Raises:
        ValueError: If the device already has a pending downlink or capture data is invalid.
        grpc.RpcError: If ChirpStack fails outside the expected stream deadline.
    """

    client = ChirpStackClient(settings)
    with open_downlink_exchange(
        client,
        target.dev_eui,
        STATUS_QUERY,
        confirmed=True,
        capture_timeout=capture_timeout,
        label=target.name,
    ) as exchange:
        report: dict[str, Any] = {
            "name": target.name,
            "dev_eui": target.dev_eui,
            "capture_started_at": format_aware_rfc3339(exchange.started_at),
            "queue_item_id": exchange.queue_item_id,
            "f_port": STATUS_QUERY.f_port,
            "payload": STATUS_QUERY.payload.hex(),
            "confirmed": True,
            "delivery_events": [],
            "status_uplinks": [],
            "decoded_status": {},
            "status": "waiting",
        }
        return status_stream.capture_status_stream(
            client=client,
            events=exchange.events,
            report=report,
            capture_started_at=exchange.started_at,
        )


def probe_fleet_status(
    *,
    settings: ChirpStackSettings,
    capture_timeout: float,
    targets: tuple[MilesightTarget, ...] = EM500_CO2_TARGETS,
) -> dict[str, Any]:
    """Capture current calibration status from selected EM500-CO2 devices.

    Args:
        settings: Authenticated ChirpStack endpoint and tenant configuration.
        capture_timeout: Per-device event-stream duration in seconds.
        targets: Exact non-empty device subset to query concurrently.

    Returns:
        Fleet report with sorted per-device results and a completed-target count.

    Raises:
        ValueError: If no target is selected.
    """

    if not targets:
        raise ValueError("At least one EM500-CO2 target is required")
    report: dict[str, Any] = {
        "schema_version": 1,
        "operation": "em500-co2-status-query",
        "read_only": True,
        "recorded_at": utc_now_iso(),
        "target_count": len(targets),
        "f_port": STATUS_QUERY.f_port,
        "payload": STATUS_QUERY.payload.hex(),
        "results": [],
    }

    def probe_target(target: MilesightTarget) -> dict[str, Any]:
        """Probe one selected fleet target."""

        return probe_device_status(
            settings=settings,
            target=target,
            capture_timeout=capture_timeout,
        )

    def failed_target(target: MilesightTarget, error: Exception) -> dict[str, Any]:
        """Project one handled probe failure into the fleet report."""

        return {
            "name": target.name,
            "dev_eui": target.dev_eui,
            "status": "error",
            "error": f"{type(error).__name__}: {error}",
        }

    report["results"] = collect_target_results(
        targets,
        probe_target,
        failed_target,
    )
    report["completed_targets"] = status_resume.completed_target_count(report["results"])
    report["completed_at"] = utc_now_iso()
    return report


def main() -> int:
    """Print a plan or explicitly run or resume read-only status requests.

    Returns:
        Process status: zero for a dry run or complete fleet report, one for an operational
        failure or incomplete queried fleet.
    """

    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--capture-timeout", type=float, default=900)
    parser.add_argument(
        "--target",
        action="append",
        choices=[item.name for item in EM500_CO2_TARGETS],
    )
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--query", action="store_true")
    operation.add_argument("--resume", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    selected = tuple(
        target for target in EM500_CO2_TARGETS if not args.target or target.name in args.target
    )
    if not args.query and args.resume is None:
        print(
            json.dumps(
                {
                    "dry_run": True,
                    "read_only": True,
                    "targets": [item.name for item in selected],
                    "f_port": STATUS_QUERY.f_port,
                    "payload": STATUS_QUERY.payload.hex(),
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 0
    if args.report is None:
        parser.error("--report is required with --query or --resume")
    if args.capture_timeout <= 0:
        parser.error("--capture-timeout must be positive")

    def run_status_operation() -> dict[str, Any]:
        """Run the selected new-query or retained-report resume path."""

        settings = load_settings(args.env_file)
        if args.resume is not None:
            payload = load_json_object(args.resume)
            return status_resume.resume_fleet_status(
                settings=settings,
                report=payload,
                capture_timeout=args.capture_timeout,
            )
        return probe_fleet_status(
            settings=settings,
            capture_timeout=args.capture_timeout,
            targets=selected,
        )

    return run_json_report_command(
        run_status_operation,
        output_path=args.report,
        failure_prefix="EM500 status probe failed",
        handled_errors=(grpc.RpcError, OSError, ValueError),
        exit_code=lambda report: (
            0 if report["completed_targets"] == report["target_count"] else 1
        ),
    )


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "STATUS_QUERY",
    "probe_device_status",
    "probe_fleet_status",
]
