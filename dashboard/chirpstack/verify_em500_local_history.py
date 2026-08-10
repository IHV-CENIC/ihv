#!/usr/bin/env python3
"""Plan and execute EM500-CO2 local-history verification across the active fleet.

This command owns ThingsBoard device selection, guarded ChirpStack queries, fleet
concurrency, CLI validation, and durable report output. Read-only observation comparison and
queued-capture resumption live in their direct owner modules.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from typing import Any

import grpc

from dashboard.chirpstack import em500_local_history_comparison as history_comparison
from dashboard.chirpstack import em500_local_history_resume as history_resume
from dashboard.chirpstack.client import ChirpStackClient, ChirpStackSettings, load_settings
from dashboard.chirpstack.history_recovery import MilesightFamily
from dashboard.chirpstack.milesight_reliability_features import TARGETS, MilesightTarget
from dashboard.chirpstack.probe_milesight_history import probe_range
from dashboard.thingsboard.thingsboard_device_queries import (
    device_id,
    device_name,
    load_device_snapshot,
)
from scripts.json_helpers import write_json


CO2_TARGETS = tuple(target for target in TARGETS if target.family == "em500-co2")
CLOCK_SEARCH_PADDING_SECONDS = 60


def _verify_target(
    *,
    settings: ChirpStackSettings,
    target: MilesightTarget,
    expected: list[dict[str, Any]],
    capture_timeout: float,
) -> dict[str, Any]:
    """Query one recent stored range and compare it with ThingsBoard.

    Args:
        settings: Authenticated ChirpStack endpoint and tenant configuration.
        target: Exact allowlisted EM500-CO2 device to query.
        expected: Retained ThingsBoard observations to recover from device history.
        capture_timeout: Maximum device-event stream duration in seconds.

    Returns:
        Per-device query, delivery, decoded-record, and exact-match evidence.

    Raises:
        grpc.RpcError: If ChirpStack query or stream operations fail.
        ValueError: If the queue or returned history violates the probe contract.
    """

    start = int(expected[0]["ts"] // 1000) - CLOCK_SEARCH_PADDING_SECONDS
    end = int(expected[0]["ts"] // 1000) + CLOCK_SEARCH_PADDING_SECONDS
    probe = probe_range(
        client=ChirpStackClient(settings),
        dev_eui=target.dev_eui,
        family=MilesightFamily.EM500_CO2,
        start=start,
        end=end,
        capture_timeout=capture_timeout,
        confirmed=True,
    )
    matches = history_comparison.match_history_records(expected, probe["decoded_records"])
    verified = (
        probe["stream_status"] == "history-received"
        and probe["confirmed_acknowledged"] is True
        and probe["queue_items_after_capture"] == 0
        and len(matches) == len(expected)
        and all(item["values_match"] for item in matches)
    )
    return {
        "name": target.name,
        "dev_eui": target.dev_eui,
        "expected_thingsboard_observations": expected,
        "query_start": start,
        "query_end": end,
        "probe": probe,
        "matches": matches,
        "verified": verified,
    }


def verify_fleet_history(
    *,
    settings: ChirpStackSettings,
    thingsboard_config: Path,
    capture_timeout: float,
    query: bool,
) -> dict[str, Any]:
    """Plan or execute recent local-history verification for all EM500-CO2 units.

    Args:
        settings: Authenticated ChirpStack endpoint and tenant configuration.
        thingsboard_config: ThingsBoard credential file used to load retained observations.
        capture_timeout: Maximum device-event stream duration per target.
        query: Whether to enqueue live queries instead of returning a dry-run plan.

    Returns:
        Stable fleet plan or sorted execution report with verified-target totals.

    Raises:
        ValueError: If a configured device or complete recent observation is missing.
    """

    recorded_at = datetime.now(timezone.utc)
    cutoff = recorded_at - timedelta(minutes=30)
    snapshot = load_device_snapshot(thingsboard_config, page_size=100)
    infos = {device_name(item): item for item in snapshot.device_infos}
    plans: dict[str, list[dict[str, Any]]] = {}
    for target in CO2_TARGETS:
        current_id = device_id(infos.get(target.name, {}))
        if current_id is None:
            raise ValueError(f"ThingsBoard device is missing: {target.name}")
        observations = history_comparison.recent_complete_observations(
            session=snapshot.session,
            current_device_id=current_id,
            cutoff=cutoff,
        )
        plans[target.name] = history_comparison.select_latest_observation(observations)
    report: dict[str, Any] = {
        "schema_version": 1,
        "operation": "em500-co2-local-history-verification",
        "recorded_at": recorded_at.isoformat().replace("+00:00", "Z"),
        "thingsboard_cutoff": cutoff.isoformat().replace("+00:00", "Z"),
        "query": query,
        "target_count": len(CO2_TARGETS),
        "results": [],
    }
    if not query:
        report["plans"] = [
            {
                "name": target.name,
                "dev_eui": target.dev_eui,
                "expected_thingsboard_observations": plans[target.name],
            }
            for target in CO2_TARGETS
        ]
        return report
    with ThreadPoolExecutor(max_workers=len(CO2_TARGETS)) as executor:
        futures = {
            executor.submit(
                _verify_target,
                settings=settings,
                target=target,
                expected=plans[target.name],
                capture_timeout=capture_timeout,
            ): target
            for target in CO2_TARGETS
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
                        "verified": False,
                        "error": f"{type(error).__name__}: {error}",
                    }
                )
    report["results"].sort(key=lambda item: item["name"])
    report["verified_targets"] = sum(
        item.get("verified") is True for item in report["results"]
    )
    report["completed_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    return report


def main() -> int:
    """Run a dry-run plan or explicitly query or resume recent local history.

    Returns:
        Process status indicating whether every requested target verified successfully.
    """

    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument(
        "--thingsboard-config",
        type=Path,
        default=Path("dashboard/thingsboard-credentials.secret.yaml"),
    )
    parser.add_argument("--capture-timeout", type=float, default=900)
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--query", action="store_true")
    operation.add_argument("--resume", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if (args.query or args.resume is not None) and args.report is None:
        parser.error("--report is required with --query or --resume")
    if args.capture_timeout <= 0:
        parser.error("--capture-timeout must be positive")
    try:
        settings = load_settings(args.env_file)
        if args.resume is not None:
            payload = json.loads(args.resume.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("History-verification report is not an object")
            report = history_resume.resume_fleet_history(
                settings=settings,
                report=payload,
                capture_timeout=args.capture_timeout,
            )
        else:
            report = verify_fleet_history(
                settings=settings,
                thingsboard_config=args.thingsboard_config,
                capture_timeout=args.capture_timeout,
                query=args.query,
            )
    except (grpc.RpcError, OSError, ValueError) as error:
        print(f"EM500 local-history verification failed: {error}", file=sys.stderr)
        return 1
    if args.report is not None:
        write_json(args.report, report, create_parents=True, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    if not args.query and args.resume is None:
        return 0
    return 0 if report["verified_targets"] == report["target_count"] else 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["verify_fleet_history"]
