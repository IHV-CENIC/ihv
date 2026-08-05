#!/usr/bin/env python3
"""Determine whether EM500-CO2 status reports expose calibration configuration."""

from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

import grpc

from dashboard.chirpstack.client import ChirpStackClient, ChirpStackSettings, load_settings
from dashboard.chirpstack.history_recovery import DownlinkQuery
from dashboard.chirpstack.milesight_reliability_features import TARGETS, MilesightTarget
from scripts.json_helpers import write_json


STATUS_QUERY = DownlinkQuery(f_port=85, payload=bytes.fromhex("ff28ff"), maximum_records=0)
CO2_TARGETS = tuple(target for target in TARGETS if target.family == "em500-co2")
CALIBRATION_FIELDS = (
    "co2_calibration_config",
    "co2_abc_calibration_schedule",
    "co2_calibration_settings",
)


def _utc_now() -> str:
    """Return the current UTC time in the report timestamp format."""

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _event_is_fresh(body: dict[str, Any], started_at: datetime) -> bool:
    """Return whether an event was emitted after the status capture began."""

    value = body.get("time")
    if not isinstance(value, str):
        return False
    try:
        emitted_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return emitted_at.astimezone(timezone.utc) >= started_at


def _captured_delivery(description: str, body: dict[str, Any]) -> dict[str, Any]:
    """Return non-secret delivery evidence for one status request."""

    return {
        "description": description,
        "time": body.get("time"),
        "queue_item_id": body.get("queueItemId"),
        "acknowledged": body.get("acknowledged"),
        "f_cnt_down": body.get("fCntDown"),
        "gateway_id": body.get("gatewayId"),
    }


def _captured_uplink(body: dict[str, Any], raw: bytes) -> dict[str, Any]:
    """Return the status-response fields needed for durable verification."""

    decoded = body.get("object")
    return {
        "time": body.get("time"),
        "f_cnt": body.get("fCnt"),
        "f_port": body.get("fPort"),
        "adr": body.get("adr"),
        "dr": body.get("dr"),
        "data": raw.hex(),
        "object": decoded if isinstance(decoded, dict) else {},
    }


def probe_device_status(
    *,
    settings: ChirpStackSettings,
    target: MilesightTarget,
    capture_timeout: float,
) -> dict[str, Any]:
    """Request one device's current status without changing its configuration."""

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
    acknowledged = False
    gateway_transmitted = False
    response_observed = False
    try:
        for event in events:  # type: ignore[union-attr]
            body = json.loads(event.body)
            if event.description in {"ack", "txack"}:
                captured = _captured_delivery(event.description, body)
                if captured["queue_item_id"] != queue_item_id:
                    continue
                report["delivery_events"].append(captured)
                if event.description == "txack":
                    gateway_transmitted = True
                if event.description == "ack" and body.get("acknowledged") is True:
                    acknowledged = True
            elif (
                event.description == "up"
                and _event_is_fresh(body, started_at)
                and body.get("fPort") == STATUS_QUERY.f_port
                and gateway_transmitted
            ):
                raw = base64.b64decode(body.get("data", ""))
                captured = _captured_uplink(body, raw)
                decoded = captured["object"]
                report["status_uplinks"].append(captured)
                report["decoded_status"].update(decoded)
                response_observed = True
            if acknowledged and response_observed:
                reports_calibration = any(
                    field in report["decoded_status"] for field in CALIBRATION_FIELDS
                )
                report["status"] = (
                    "reported-with-calibration-state"
                    if reports_calibration
                    else "reported-without-calibration-state"
                )
                break
    except grpc.RpcError as error:
        if error.code() is not grpc.StatusCode.DEADLINE_EXCEEDED:
            raise
        report["status"] = "deadline-exceeded"
    finally:
        events.cancel()  # type: ignore[union-attr]
    report["confirmed_acknowledged"] = acknowledged
    report["gateway_transmitted"] = gateway_transmitted
    report["response_observed"] = response_observed
    report["calibration_state_reported"] = any(
        field in report["decoded_status"] for field in CALIBRATION_FIELDS
    )
    report["queue_items_after_capture"] = ChirpStackClient(settings).queue_count(
        target.dev_eui
    )
    report["completed_at"] = _utc_now()
    return report


def probe_fleet_status(
    *,
    settings: ChirpStackSettings,
    capture_timeout: float,
    targets: tuple[MilesightTarget, ...] = CO2_TARGETS,
) -> dict[str, Any]:
    """Capture current calibration status from the selected EM500-CO2 fleet."""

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
    report["completed_targets"] = sum(
        item.get("status")
        in {
            "reported-with-calibration-state",
            "reported-without-calibration-state",
        }
        and item.get("confirmed_acknowledged") is True
        and item.get("queue_items_after_capture") == 0
        for item in report["results"]
    )
    report["completed_at"] = _utc_now()
    return report


def resume_device_status(
    *,
    settings: ChirpStackSettings,
    pending: dict[str, Any],
    capture_timeout: float,
) -> dict[str, Any]:
    """Resume one pending status capture without enqueueing another downlink."""

    client = ChirpStackClient(settings)
    report = json.loads(json.dumps(pending))
    started_at = datetime.fromisoformat(
        str(report["capture_started_at"]).replace("Z", "+00:00")
    )
    events = client.stream_device_events(str(report["dev_eui"]), timeout=capture_timeout)
    queue_item_id = report["queue_item_id"]
    delivery_keys = {
        (item.get("description"), item.get("time"))
        for item in report.get("delivery_events", [])
    }
    uplink_times = {item.get("time") for item in report.get("status_uplinks", [])}
    acknowledged = report.get("confirmed_acknowledged") is True
    gateway_transmitted = report.get("gateway_transmitted") is True
    response_observed = report.get("response_observed") is True
    report["status"] = "waiting"
    try:
        for event in events:  # type: ignore[union-attr]
            body = json.loads(event.body)
            if event.description in {"ack", "txack"}:
                captured = _captured_delivery(event.description, body)
                if captured["queue_item_id"] != queue_item_id:
                    continue
                key = (captured["description"], captured["time"])
                if key not in delivery_keys:
                    report["delivery_events"].append(captured)
                    delivery_keys.add(key)
                if event.description == "txack":
                    gateway_transmitted = True
                if event.description == "ack" and body.get("acknowledged") is True:
                    acknowledged = True
            elif (
                event.description == "up"
                and _event_is_fresh(body, started_at)
                and body.get("fPort") == STATUS_QUERY.f_port
                and gateway_transmitted
                and body.get("time") not in uplink_times
            ):
                raw = base64.b64decode(body.get("data", ""))
                captured = _captured_uplink(body, raw)
                report["status_uplinks"].append(captured)
                uplink_times.add(body.get("time"))
                report["decoded_status"].update(captured["object"])
                response_observed = True
            if acknowledged and response_observed:
                reports_calibration = any(
                    field in report["decoded_status"] for field in CALIBRATION_FIELDS
                )
                report["status"] = (
                    "reported-with-calibration-state"
                    if reports_calibration
                    else "reported-without-calibration-state"
                )
                break
    except grpc.RpcError as error:
        if error.code() is not grpc.StatusCode.DEADLINE_EXCEEDED:
            raise
        report["status"] = "deadline-exceeded"
    finally:
        events.cancel()  # type: ignore[union-attr]
    report["confirmed_acknowledged"] = acknowledged
    report["gateway_transmitted"] = gateway_transmitted
    report["response_observed"] = response_observed
    report["calibration_state_reported"] = any(
        field in report["decoded_status"] for field in CALIBRATION_FIELDS
    )
    report["queue_items_after_capture"] = ChirpStackClient(settings).queue_count(
        str(report["dev_eui"])
    )
    report["completed_at"] = _utc_now()
    return report


def _completed_target_count(results: list[dict[str, Any]]) -> int:
    """Return the number of fully correlated status exchanges."""

    return sum(
        item.get("status")
        in {
            "reported-with-calibration-state",
            "reported-without-calibration-state",
        }
        and item.get("confirmed_acknowledged") is True
        and item.get("queue_items_after_capture") == 0
        for item in results
    )


def resume_fleet_status(
    *,
    settings: ChirpStackSettings,
    report: dict[str, Any],
    capture_timeout: float,
) -> dict[str, Any]:
    """Finish pending fleet results while preserving their original queue identities."""

    results = report.get("results")
    if not isinstance(results, list):
        raise ValueError("Status report is missing its results list")
    pending = [
        item
        for item in results
        if isinstance(item, dict)
        and not (
            item.get("confirmed_acknowledged") is True
            and item.get("response_observed") is True
            and item.get("queue_items_after_capture") == 0
        )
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
    """Print a dry-run plan or explicitly enqueue read-only status requests."""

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
        parser.error("--report is required with --query")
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
    "CALIBRATION_FIELDS",
    "CO2_TARGETS",
    "STATUS_QUERY",
    "probe_device_status",
    "probe_fleet_status",
    "resume_device_status",
    "resume_fleet_status",
]
