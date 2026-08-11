#!/usr/bin/env python3
"""Plan and execute guarded EM500-CO2 status queries across the active fleet.

This command owns new downlink mutation, target selection, fleet concurrency, CLI validation,
and report output. Shared stream lifecycle and retained-report resume behavior live in their
direct owner modules.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

import grpc

from dashboard.chirpstack import em500_status_resume as status_resume
from dashboard.chirpstack import em500_status_stream as status_stream
from dashboard.chirpstack.client import ChirpStackClient, ChirpStackSettings, load_settings
from dashboard.chirpstack.history_recovery import DownlinkQuery
from dashboard.chirpstack.milesight_reliability_features import TARGETS, MilesightTarget
from scripts.json_helpers import write_json


STATUS_QUERY = DownlinkQuery(
    f_port=status_stream.STATUS_RESPONSE_F_PORT,
    payload=bytes.fromhex("ff28ff"),
    maximum_records=0,
)
CO2_TARGETS = tuple(target for target in TARGETS if target.family == "em500-co2")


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
    queue_before = client.queue_count(target.dev_eui)
    if queue_before:
        raise ValueError(f"{target.name} queue is not empty: {queue_before}")
    events = client.stream_device_events(target.dev_eui, timeout=capture_timeout)
    started_at = datetime.now(timezone.utc)
    queue_item_id = client.enqueue(target.dev_eui, STATUS_QUERY, confirmed=True)
    report: dict[str, Any] = {
        "name": target.name,
        "dev_eui": target.dev_eui,
        "capture_started_at": started_at.isoformat().replace("+00:00", "Z"),
        "queue_item_id": queue_item_id,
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
        events=events,
        report=report,
        capture_started_at=started_at,
    )


def probe_fleet_status(
    *,
    settings: ChirpStackSettings,
    capture_timeout: float,
    targets: tuple[MilesightTarget, ...] = CO2_TARGETS,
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
        "recorded_at": status_stream.utc_now(),
        "target_count": len(targets),
        "f_port": STATUS_QUERY.f_port,
        "payload": STATUS_QUERY.payload.hex(),
        "results": [],
    }
    with ThreadPoolExecutor(max_workers=len(targets)) as executor:
        futures = {
            executor.submit(
                probe_device_status,
                settings=settings,
                target=target,
                capture_timeout=capture_timeout,
            ): target
            for target in targets
        }
        for future in as_completed(futures):
            target = futures[future]
            try:
                report["results"].append(future.result())
            except (grpc.RpcError, OSError, ValueError) as error:
                report["results"].append(
                    {
                        "name": target.name,
                        "dev_eui": target.dev_eui,
                        "status": "error",
                        "error": f"{type(error).__name__}: {error}",
                    }
                )
    report["results"].sort(key=lambda item: item["name"])
    report["completed_targets"] = status_resume.completed_target_count(report["results"])
    report["completed_at"] = status_stream.utc_now()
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
        choices=[item.name for item in CO2_TARGETS],
    )
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--query", action="store_true")
    operation.add_argument("--resume", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    selected = tuple(
        target for target in CO2_TARGETS if not args.target or target.name in args.target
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
    try:
        settings = load_settings(args.env_file)
        if args.resume is not None:
            payload = json.loads(args.resume.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("Status report is not an object")
            report = status_resume.resume_fleet_status(
                settings=settings,
                report=payload,
                capture_timeout=args.capture_timeout,
            )
        else:
            report = probe_fleet_status(
                settings=settings,
                capture_timeout=args.capture_timeout,
                targets=selected,
            )
    except (grpc.RpcError, OSError, ValueError) as error:
        print(f"EM500 status probe failed: {error}", file=sys.stderr)
        return 1
    write_json(args.report, report, create_parents=True, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["completed_targets"] == report["target_count"] else 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "CO2_TARGETS",
    "STATUS_QUERY",
    "probe_device_status",
    "probe_fleet_status",
]
