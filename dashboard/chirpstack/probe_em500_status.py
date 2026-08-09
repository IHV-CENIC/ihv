#!/usr/bin/env python3
"""Orchestrate guarded EM500-CO2 status queries and resumable fleet reports.

Queue mutation and stream lifecycle stay here. Pure event correlation and report-state
transitions live in :mod:`dashboard.chirpstack.milesight_status_probe_capture`.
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

from dashboard.chirpstack.client import ChirpStackClient, ChirpStackSettings, load_settings
from dashboard.chirpstack.history_recovery import DownlinkQuery
from dashboard.chirpstack.milesight_status_probe_capture import (
    MilesightStatusProbeCapture as _MilesightStatusProbeCapture,
)
from dashboard.chirpstack.milesight_reliability_features import TARGETS, MilesightTarget
from scripts.json_helpers import write_json


STATUS_QUERY = DownlinkQuery(f_port=85, payload=bytes.fromhex("ff28ff"), maximum_records=0)
CO2_TARGETS = tuple(target for target in TARGETS if target.family == "em500-co2")
_COMPLETED_STATUSES = frozenset(
    {"reported-with-calibration-state", "reported-without-calibration-state"}
)


def _utc_now() -> str:
    """Return the current UTC time in the durable report format.

    Returns:
        ISO-8601 UTC timestamp with a ``Z`` suffix.
    """

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _capture_status_stream(
    *,
    client: ChirpStackClient,
    events: object,
    report: dict[str, Any],
    capture_started_at: datetime,
) -> dict[str, Any]:
    """Consume one bounded event stream through the canonical status state machine.

    Args:
        client: Authenticated client used for the final queue check.
        events: Open ChirpStack device-event stream, cancelled before returning.
        report: Initial or resumed mutable status report.
        capture_started_at: Original query boundary used for freshness checks.

    Returns:
        The supplied report with correlated evidence and terminal state.

    Raises:
        grpc.RpcError: If ChirpStack fails outside the expected stream deadline.
        ValueError: If retained report or event data does not satisfy the capture contract.
    """

    report["status"] = "waiting"
    capture = _MilesightStatusProbeCapture(
        queue_item_id=str(report["queue_item_id"]),
        capture_started_at=capture_started_at,
        response_f_port=STATUS_QUERY.f_port,
        report=report,
    )
    try:
        for event in events:  # type: ignore[union-attr]
            if capture.consume(event):
                break
    except grpc.RpcError as error:
        if error.code() is not grpc.StatusCode.DEADLINE_EXCEEDED:
            raise
        capture.mark_deadline_exceeded()
    finally:
        events.cancel()  # type: ignore[union-attr]
    capture.finalize()
    report["queue_items_after_capture"] = client.queue_count(str(report["dev_eui"]))
    report["completed_at"] = _utc_now()
    return report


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
    return _capture_status_stream(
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
        "recorded_at": _utc_now(),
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
    report["completed_targets"] = _completed_target_count(report["results"])
    report["completed_at"] = _utc_now()
    return report


def resume_device_status(
    *,
    settings: ChirpStackSettings,
    pending: dict[str, Any],
    capture_timeout: float,
) -> dict[str, Any]:
    """Resume one pending status capture without enqueueing another downlink.

    Args:
        settings: Authenticated ChirpStack endpoint and tenant configuration.
        pending: Retained per-device report containing the original queue identity.
        capture_timeout: Maximum event-stream duration in seconds.

    Returns:
        Detached report with old and newly correlated evidence merged once.

    Raises:
        KeyError: If the retained report lacks its capture boundary, device, or queue ID.
        ValueError: If retained report or event data does not satisfy the capture contract.
        grpc.RpcError: If ChirpStack fails outside the expected stream deadline.
    """

    client = ChirpStackClient(settings)
    report = json.loads(json.dumps(pending))
    started_at = datetime.fromisoformat(
        str(report["capture_started_at"]).replace("Z", "+00:00")
    )
    events = client.stream_device_events(str(report["dev_eui"]), timeout=capture_timeout)
    return _capture_status_stream(
        client=client,
        events=events,
        report=report,
        capture_started_at=started_at,
    )


def _status_exchange_complete(result: dict[str, Any]) -> bool:
    """Return whether one result proves a terminal response, ACK, and empty queue.

    Args:
        result: Per-device status result from an initial or resumed capture.

    Returns:
        ``True`` only when every completion invariant is present.
    """

    return (
        result.get("status") in _COMPLETED_STATUSES
        and result.get("confirmed_acknowledged") is True
        and result.get("response_observed") is True
        and result.get("queue_items_after_capture") == 0
    )


def _completed_target_count(results: list[dict[str, Any]]) -> int:
    """Return the number of fully correlated status exchanges.

    Args:
        results: Per-device status results from one fleet report.

    Returns:
        Count of results satisfying every completion invariant.
    """

    return sum(_status_exchange_complete(item) for item in results)


def resume_fleet_status(
    *,
    settings: ChirpStackSettings,
    report: dict[str, Any],
    capture_timeout: float,
) -> dict[str, Any]:
    """Finish pending fleet results while preserving original queue identities.

    Args:
        settings: Authenticated ChirpStack endpoint and tenant configuration.
        report: Mutable fleet report containing retained per-device results.
        capture_timeout: Per-device event-stream duration in seconds.

    Returns:
        The supplied report with pending results replaced and completion recounted.

    Raises:
        ValueError: If the fleet report does not contain a results list.
    """

    results = report.get("results")
    if not isinstance(results, list):
        raise ValueError("Status report is missing its results list")
    pending = [
        item
        for item in results
        if isinstance(item, dict) and not _status_exchange_complete(item)
    ]
    pending.sort(key=lambda item: str(item.get("name", "")), reverse=True)
    replacements: dict[str, dict[str, Any]] = {}
    for item in pending:
        try:
            replacements[str(item["name"])] = resume_device_status(
                settings=settings,
                pending=item,
                capture_timeout=capture_timeout,
            )
        except (grpc.RpcError, OSError, ValueError) as error:
            failed = json.loads(json.dumps(item))
            failed["status"] = "resume-error"
            failed["resume_error"] = f"{type(error).__name__}: {error}"
            replacements[str(item["name"])] = failed
    report["results"] = sorted(
        [replacements.get(str(item.get("name")), item) for item in results],
        key=lambda item: item["name"],
    )
    report["completed_targets"] = _completed_target_count(report["results"])
    report["completed_at"] = _utc_now()
    return report


def main() -> int:
    """Print a plan or explicitly run/resume read-only status requests.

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
            report = resume_fleet_status(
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
    "resume_device_status",
    "resume_fleet_status",
]
