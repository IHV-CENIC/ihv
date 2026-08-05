#!/usr/bin/env python3
"""Verify recent EM500-CO2 local history against retained ThingsBoard values."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from typing import Any

import grpc

from dashboard.chirpstack.client import ChirpStackClient, ChirpStackSettings, load_settings
from dashboard.chirpstack.history_recovery import MilesightFamily
from dashboard.chirpstack.milesight_reliability_features import TARGETS, MilesightTarget
from dashboard.chirpstack.milesight_history_probe_capture import (
    MilesightHistoryProbeCapture,
)
from dashboard.chirpstack.probe_milesight_history import probe_range
from dashboard.thingsboard.thingsboard_device_queries import (
    device_id,
    device_name,
    load_device_snapshot,
)
from dashboard.thingsboard.thingsboard_telemetry_reads import fetch_timeseries_rows
from scripts.json_helpers import write_json


CO2_TARGETS = tuple(target for target in TARGETS if target.family == "em500-co2")
MEASUREMENT_KEYS = (
    "data_co2",
    "data_pressure",
    "data_temperature",
    "data_humidity",
)
MAX_TIMESTAMP_DIFFERENCE_MS = 60_000
CLOCK_SEARCH_PADDING_SECONDS = 60


def _numeric_value(key: str, value: Any) -> int | float:
    """Normalize one ThingsBoard measurement to the Milesight decoder type."""

    return int(value) if key == "data_co2" else float(value)


def _recent_complete_observations(
    *,
    session: Any,
    current_device_id: str,
    cutoff: datetime,
) -> list[dict[str, Any]]:
    """Return complete recent measurement bundles in ascending timestamp order."""

    cutoff_ms = int(cutoff.timestamp() * 1000)
    rows = fetch_timeseries_rows(
        session,
        device_id=current_device_id,
        keys=MEASUREMENT_KEYS,
        start_ts=int((cutoff - timedelta(hours=4)).timestamp() * 1000),
        end_ts=cutoff_ms,
        limit=1000,
    )
    by_timestamp: dict[int, dict[str, int | float]] = {}
    for key in MEASUREMENT_KEYS:
        for row in rows.get(key, []):
            timestamp = row.get("ts")
            if isinstance(timestamp, int):
                by_timestamp.setdefault(timestamp, {})[key] = _numeric_value(
                    key, row.get("value")
                )
    return [
        {"ts": timestamp, "values": values}
        for timestamp, values in sorted(by_timestamp.items())
        if set(values) == set(MEASUREMENT_KEYS)
    ]


def _select_latest_observation(
    observations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Select the newest complete observation before the safe cutoff."""

    if not observations:
        raise ValueError("No complete recent observation is available")
    return [observations[-1]]


def _matching_records(
    expected: list[dict[str, Any]],
    decoded: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Match identical device records to nearby ThingsBoard arrivals."""

    matches: list[dict[str, Any]] = []
    used: set[int] = set()
    for observation in expected:
        candidates = [
            (abs(int(record["ts"]) - int(observation["ts"])), index, record)
            for index, record in enumerate(decoded)
            if index not in used and record.get("values") == observation.get("values")
        ]
        if not candidates:
            continue
        difference, index, record = min(candidates, key=lambda item: item[0])
        if difference > MAX_TIMESTAMP_DIFFERENCE_MS:
            continue
        used.add(index)
        matches.append(
            {
                "thingsboard_timestamp_ms": observation["ts"],
                "device_timestamp_ms": record["ts"],
                "timestamp_difference_ms": difference,
                "values_match": True,
            }
        )
    return matches


def _verify_target(
    *,
    settings: ChirpStackSettings,
    target: MilesightTarget,
    expected: list[dict[str, Any]],
    capture_timeout: float,
) -> dict[str, Any]:
    """Query one recent stored range and compare it with ThingsBoard."""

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
    matches = _matching_records(expected, probe["decoded_records"])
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


def _finalize_result(result: dict[str, Any]) -> dict[str, Any]:
    """Recompute exact-value verification from one captured probe."""

    finalized = json.loads(json.dumps(result))
    probe = finalized.get("probe")
    expected = finalized.get("expected_thingsboard_observations")
    if not isinstance(probe, dict) or not isinstance(expected, list):
        finalized["verified"] = False
        return finalized
    decoded = probe.get("decoded_records")
    if not isinstance(decoded, list):
        finalized["verified"] = False
        return finalized
    matches = _matching_records(expected, decoded)
    finalized["matches"] = matches
    finalized["verified"] = (
        probe.get("stream_status") == "history-received"
        and probe.get("confirmed_acknowledged") is True
        and probe.get("queue_items_after_capture") == 0
        and len(matches) == len(expected)
        and all(item["values_match"] for item in matches)
    )
    return finalized


def _resume_target(
    *,
    settings: ChirpStackSettings,
    result: dict[str, Any],
    capture_started_at: datetime,
    capture_timeout: float,
) -> dict[str, Any]:
    """Resume one queued history capture without enqueueing another request."""

    resumed = json.loads(json.dumps(result))
    probe = resumed["probe"]
    client = ChirpStackClient(settings)
    events = client.stream_device_events(resumed["dev_eui"], timeout=capture_timeout)
    capture = MilesightHistoryProbeCapture(
        family=MilesightFamily.EM500_CO2,
        response_type=0x6C,
        expected_records=len(resumed["expected_thingsboard_observations"]),
        queue_item_id=probe["queue_item_id"],
        capture_started_at=capture_started_at,
        confirmed=True,
        report=probe,
    )
    try:
        for event in events:  # type: ignore[union-attr]
            if capture.consume(event):
                break
    except grpc.RpcError as error:
        if probe["stream_status"] != "history-received":
            probe["stream_status"] = error.code().name.lower()
    finally:
        events.cancel()  # type: ignore[union-attr]
    probe["queue_items_after_capture"] = client.queue_count(resumed["dev_eui"])
    return _finalize_result(resumed)


def resume_fleet_history(
    *,
    settings: ChirpStackSettings,
    report: dict[str, Any],
    capture_timeout: float,
) -> dict[str, Any]:
    """Finish pending fleet captures while preserving their queue identities."""

    results = report.get("results")
    if not isinstance(results, list):
        raise ValueError("History-verification report is missing its results list")
    capture_started_at = datetime.fromisoformat(
        str(report["recorded_at"]).replace("Z", "+00:00")
    )
    finalized = [_finalize_result(item) for item in results]
    pending = [
        item
        for item in finalized
        if item["verified"] is not True and isinstance(item.get("probe"), dict)
    ]
    replacements: dict[str, dict[str, Any]] = {}
    if pending:
        with ThreadPoolExecutor(max_workers=len(pending)) as executor:
            futures = {
                executor.submit(
                    _resume_target,
                    settings=settings,
                    result=item,
                    capture_started_at=capture_started_at,
                    capture_timeout=capture_timeout,
                ): item
                for item in pending
            }
            for future in as_completed(futures):
                item = futures[future]
                try:
                    replacements[item["name"]] = future.result()
                except (grpc.RpcError, OSError, ValueError) as error:
                    failed = json.loads(json.dumps(item))
                    failed["resume_error"] = f"{type(error).__name__}: {error}"
                    replacements[item["name"]] = failed
    report["results"] = sorted(
        [replacements.get(item["name"], item) for item in finalized],
        key=lambda item: item["name"],
    )
    report["verified_targets"] = sum(item["verified"] is True for item in report["results"])
    report["completed_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    return report


def verify_fleet_history(
    *,
    settings: ChirpStackSettings,
    thingsboard_config: Path,
    capture_timeout: float,
    query: bool,
) -> dict[str, Any]:
    """Plan or execute recent local-history verification for all EM500-CO2 units."""

    recorded_at = datetime.now(timezone.utc)
    cutoff = recorded_at - timedelta(minutes=30)
    snapshot = load_device_snapshot(thingsboard_config, page_size=100)
    infos = {device_name(item): item for item in snapshot.device_infos}
    plans: dict[str, list[dict[str, Any]]] = {}
    for target in CO2_TARGETS:
        current_id = device_id(infos.get(target.name, {}))
        if current_id is None:
            raise ValueError(f"ThingsBoard device is missing: {target.name}")
        observations = _recent_complete_observations(
            session=snapshot.session,
            current_device_id=current_id,
            cutoff=cutoff,
        )
        plans[target.name] = _select_latest_observation(observations)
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
    """Run a dry-run plan or explicitly query recent local history."""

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
            report = resume_fleet_history(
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


__all__ = [
    "CLOCK_SEARCH_PADDING_SECONDS",
    "MAX_TIMESTAMP_DIFFERENCE_MS",
    "resume_fleet_history",
    "verify_fleet_history",
]
