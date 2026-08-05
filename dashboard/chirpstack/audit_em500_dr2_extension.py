#!/usr/bin/env python3
"""Correlate the first DR2 uplinks after extending the weak-node pilot."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from typing import Any

import grpc

from dashboard.chirpstack.client import ChirpStackClient, ChirpStackSettings, load_settings
from dashboard.chirpstack.device_management import ChirpStackDeviceManager
from dashboard.chirpstack.milesight_dr2_pilot_planning import (
    PILOT_CANDIDATES,
    PILOT_PROFILE_NAME,
)
from dashboard.chirpstack.milesight_reliability_features import TARGETS, MilesightTarget
from dashboard.thingsboard.thingsboard_device_queries import (
    device_id,
    device_name,
    load_device_snapshot,
)
from dashboard.thingsboard.thingsboard_telemetry_reads import fetch_timeseries_rows
from scripts.json_helpers import write_json


EXTENSION_TARGETS = tuple(
    target for target in PILOT_CANDIDATES if target.name.endswith(("-6", "-8"))
)
RF_KEYS = ("f_cnt", "dr", "rssi", "snr")
MAX_THINGSBOARD_LAG_MS = 2_000


def _parse_timestamp(value: str) -> datetime:
    """Return one RFC 3339 timestamp as a timezone-aware UTC datetime."""

    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def _iso_from_ms(value: int) -> str:
    """Return one millisecond Unix timestamp in UTC ISO-8601 form."""

    return (
        datetime.fromtimestamp(value / 1_000, timezone.utc).isoformat().replace("+00:00", "Z")
    )


def latest_uplink_after(
    settings: ChirpStackSettings,
    *,
    target: MilesightTarget,
    not_before: datetime,
    timeout_seconds: float,
) -> dict[str, Any]:
    """Return the newest retained target uplink at or after the assignment boundary."""

    latest: dict[str, Any] | None = None
    stream = ChirpStackClient(settings).stream_device_events(
        target.dev_eui,
        timeout=timeout_seconds,
    )
    try:
        for item in stream:
            if item.description != "up":
                continue
            event = json.loads(item.body)
            event_time = event.get("time") if isinstance(event, dict) else None
            if not isinstance(event_time, str) or _parse_timestamp(event_time) < not_before:
                continue
            if latest is None or _parse_timestamp(event_time) > _parse_timestamp(
                latest["time"]
            ):
                latest = event
    except grpc.RpcError as error:
        if error.code() != grpc.StatusCode.DEADLINE_EXCEEDED:
            raise
    if latest is None:
        raise ValueError(f"ChirpStack retained no post-assignment uplink for {target.name}")
    return latest


def _matching_row(
    rows: dict[str, list[dict[str, Any]]],
    *,
    key: str,
    timestamp_ms: int,
) -> dict[str, Any] | None:
    """Return the telemetry row at one exact ThingsBoard observation timestamp."""

    return next((row for row in rows.get(key, []) if row.get("ts") == timestamp_ms), None)


def correlate_uplink(
    *,
    target: MilesightTarget,
    event: dict[str, Any],
    rows: dict[str, list[dict[str, Any]]],
    pilot_profile_id: str,
    not_before: datetime,
) -> dict[str, Any]:
    """Correlate one DR2 ChirpStack event with its exact ThingsBoard RF record."""

    frame_counter = event.get("fCnt")
    counter_row = next(
        (
            row
            for row in rows.get("f_cnt", [])
            if isinstance(row.get("value"), (int, float, str))
            and int(row["value"]) == frame_counter
        ),
        None,
    )
    timestamp_ms = counter_row.get("ts") if isinstance(counter_row, dict) else None
    if not isinstance(timestamp_ms, int):
        timestamp_ms = -1
    dr_row = _matching_row(rows, key="dr", timestamp_ms=timestamp_ms)
    rssi_row = _matching_row(rows, key="rssi", timestamp_ms=timestamp_ms)
    snr_row = _matching_row(rows, key="snr", timestamp_ms=timestamp_ms)
    event_time = event.get("time")
    event_ms = (
        int(_parse_timestamp(event_time).timestamp() * 1_000)
        if isinstance(event_time, str)
        else -1
    )
    device_info = event.get("deviceInfo")
    if not isinstance(device_info, dict):
        device_info = {}
    rx_info = event.get("rxInfo")
    receiver = rx_info[0] if isinstance(rx_info, list) and rx_info else {}
    if not isinstance(receiver, dict):
        receiver = {}
    checks = {
        "chirpstack_identity_matches": (
            device_info.get("deviceName") == target.name
            and device_info.get("devEui") == target.dev_eui
        ),
        "pilot_profile_matches": device_info.get("deviceProfileId") == pilot_profile_id,
        "uplink_after_assignment": (
            isinstance(event_time, str) and _parse_timestamp(event_time) >= not_before
        ),
        "chirpstack_dr2": event.get("dr") == 2,
        "thingsboard_frame_counter_matches": counter_row is not None,
        "thingsboard_dr2": dr_row is not None and int(dr_row.get("value", -1)) == 2,
        "thingsboard_delivery_correlates": 0
        <= timestamp_ms - event_ms
        <= MAX_THINGSBOARD_LAG_MS,
    }
    confirmed = all(checks.values())
    thingsboard_time = _iso_from_ms(timestamp_ms) if timestamp_ms >= 0 else None
    return {
        "device": {"name": target.name, "dev_eui": target.dev_eui},
        "confirmed": confirmed,
        "checks": checks,
        "dr2_uplink": {
            "chirpstack_time": event_time,
            "thingsboard_time": thingsboard_time,
            "f_cnt": frame_counter,
            "dr": event.get("dr"),
            "rssi": receiver.get("rssi"),
            "snr": receiver.get("snr"),
            "gateway_id": receiver.get("gatewayId"),
        },
        "thingsboard": {
            "f_cnt": counter_row,
            "dr": dr_row,
            "rssi": rssi_row,
            "snr": snr_row,
            "maximum_accepted_delivery_lag_ms": MAX_THINGSBOARD_LAG_MS,
        },
        "evaluation_window": {
            "start": thingsboard_time,
            "evaluate_after": (
                _iso_from_ms(timestamp_ms + int(timedelta(hours=24).total_seconds() * 1_000))
                if timestamp_ms >= 0
                else None
            ),
        },
    }


def audit_extension(
    *,
    settings: ChirpStackSettings,
    thingsboard_config: Path,
    not_before: datetime,
    timeout_seconds: float,
) -> dict[str, Any]:
    """Collect correlated DR2 proof for both newly assigned weak nodes."""

    manager = ChirpStackDeviceManager(settings)
    profiles = manager.named_profiles(PILOT_PROFILE_NAME)
    if len(profiles) != 1:
        raise ValueError(f"Expected one live {PILOT_PROFILE_NAME} profile")
    pilot_profile_id = profiles[0].id
    expected_devices = {target.name: target.dev_eui for target in TARGETS}
    inventory = manager.inventory(expected_devices)
    queues = {name: manager.queue_count(device.dev_eui) for name, device in inventory.items()}
    if any(queues.values()):
        raise ValueError("At least one Milesight downlink queue is not empty")
    if any(
        inventory[target.name].device_profile_id != pilot_profile_id
        for target in EXTENSION_TARGETS
    ):
        raise ValueError("A DR2 extension target is not assigned to the pilot profile")
    snapshot = load_device_snapshot(thingsboard_config, page_size=100)
    infos = {device_name(item): item for item in snapshot.device_infos}
    now = datetime.now(timezone.utc)
    devices = []
    for target in EXTENSION_TARGETS:
        current_id = device_id(infos.get(target.name, {}))
        if current_id is None:
            raise ValueError(f"ThingsBoard device is missing: {target.name}")
        event = latest_uplink_after(
            settings,
            target=target,
            not_before=not_before,
            timeout_seconds=timeout_seconds,
        )
        rows = fetch_timeseries_rows(
            snapshot.session,
            device_id=current_id,
            keys=RF_KEYS,
            start_ts=int(not_before.timestamp() * 1_000),
            end_ts=int(now.timestamp() * 1_000),
            limit=1_000,
        )
        devices.append(
            correlate_uplink(
                target=target,
                event=event,
                rows=rows,
                pilot_profile_id=pilot_profile_id,
                not_before=not_before,
            )
        )
    confirmed = all(item["confirmed"] for item in devices)
    return {
        "schema_version": 1,
        "operation": "em500-co2-dr2-extension-runtime-audit",
        "recorded_at": now.isoformat().replace("+00:00", "Z"),
        "assignment_not_before": not_before.isoformat().replace("+00:00", "Z"),
        "pilot_profile_id": pilot_profile_id,
        "pilot_profile_name": PILOT_PROFILE_NAME,
        "queues": queues,
        "devices": devices,
        "result": "both-dr2-uplinks-confirmed" if confirmed else "confirmation-pending",
    }


def main() -> int:
    """Run the live extension audit and persist credential-free evidence."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument(
        "--thingsboard-config",
        type=Path,
        default=Path("dashboard/thingsboard-credentials.secret.yaml"),
    )
    parser.add_argument("--not-before", type=_parse_timestamp, required=True)
    parser.add_argument("--timeout-seconds", type=float, default=5)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.timeout_seconds <= 0:
        parser.error("--timeout-seconds must be positive")
    try:
        settings = load_settings(args.env_file)
        report = audit_extension(
            settings=settings,
            thingsboard_config=args.thingsboard_config,
            not_before=args.not_before,
            timeout_seconds=args.timeout_seconds,
        )
    except (grpc.RpcError, OSError, ValueError) as error:
        print(f"EM500 DR2 extension audit failed: {error}", file=sys.stderr)
        return 1
    write_json(args.report, report, create_parents=True, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["result"] == "both-dr2-uplinks-confirmed" else 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["audit_extension", "correlate_uplink", "latest_uplink_after"]
