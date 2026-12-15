#!/usr/bin/env python3
"""Coordinate the runtime audit after extending the weak-node DR2 pilot.

Shared retained-uplink selection belongs to :mod:`sensors.chirpstack.retained_uplinks`, and
exact ThingsBoard correlation belongs to
:mod:`sensors.chirpstack.milesight.dr2_pilot.em500_dr2_uplink_evidence`. This module retains
live profile, inventory, queue, target, and durable report orchestration.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import grpc

from sensors.chirpstack.milesight.dr2_pilot import em500_dr2_uplink_evidence
from sensors.chirpstack.client import ChirpStackSettings, load_settings
from sensors.chirpstack.device_management import ChirpStackDeviceManager
from sensors.chirpstack.milesight.dr2_pilot.dr2_pilot_planning import (
    PILOT_CANDIDATES,
    PILOT_PROFILE_NAME,
)
from sensors.chirpstack.milesight.reliability_policy import TARGETS
from sensors.chirpstack.retained_uplinks import latest_retained_uplink
from sensors.thingsboard.thingsboard_entities import entity_id_from_item
from sensors.thingsboard.thingsboard_device_queries import (
    load_device_snapshot,
)
from sensors.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows
from common.io.json_helpers import run_json_report_command
from common.values.time_helpers import format_aware_rfc3339, parse_rfc3339_utc
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


EXTENSION_TARGETS = tuple(
    target for target in PILOT_CANDIDATES if target.name.endswith(("-6", "-8"))
)


def audit_extension(
    *,
    settings: ChirpStackSettings,
    thingsboard_config: Path,
    not_before: datetime,
    timeout_seconds: float,
) -> dict[str, Any]:
    """Collect correlated DR2 proof for both newly assigned weak nodes.

    Args:
        settings: ChirpStack connection settings.
        thingsboard_config: Authenticated ThingsBoard session configuration.
        not_before: Inclusive guarded assignment boundary.
        timeout_seconds: Bounded retained-event stream duration per device.

    Returns:
        Credential-free fleet admission and correlated uplink evidence.

    Raises:
        grpc.RpcError: If a ChirpStack operation fails.
        OSError: If the ThingsBoard configuration cannot be read.
        ValueError: If profile, queue, inventory, event, or telemetry evidence is invalid.
    """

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
    infos = snapshot.by_name
    now = datetime.now(timezone.utc)
    devices = []
    for target in EXTENSION_TARGETS:
        current_id = entity_id_from_item(infos.get(target.name, {}))
        if current_id is None:
            raise ValueError(f"ThingsBoard device is missing: {target.name}")
        event = latest_retained_uplink(
            settings,
            dev_eui=target.dev_eui,
            not_before=not_before,
            timeout_seconds=timeout_seconds,
            ordering="datetime",
        )
        if event is None:
            raise ValueError(
                f"ChirpStack retained no post-assignment uplink for {target.name}"
            )
        rows = fetch_timeseries_rows(
            snapshot.session,
            device_id=current_id,
            keys=em500_dr2_uplink_evidence.RF_KEYS,
            start_ts=int(not_before.timestamp() * 1_000),
            end_ts=int(now.timestamp() * 1_000),
            limit=1_000,
        )
        devices.append(
            em500_dr2_uplink_evidence.correlate_uplink(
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
        "recorded_at": format_aware_rfc3339(now),
        "assignment_not_before": format_aware_rfc3339(not_before),
        "pilot_profile_id": pilot_profile_id,
        "pilot_profile_name": PILOT_PROFILE_NAME,
        "queues": queues,
        "devices": devices,
        "result": "both-dr2-uplinks-confirmed" if confirmed else "confirmation-pending",
    }


def main() -> int:
    """Run the live extension audit and persist credential-free evidence.

    Returns:
        Zero for complete confirmation or one for failure or pending evidence.
    """

    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument(
        "--thingsboard-config",
        type=Path,
        default=THINGSBOARD_CREDENTIALS_PATH,
    )
    parser.add_argument("--not-before", type=parse_rfc3339_utc, required=True)
    parser.add_argument("--timeout-seconds", type=float, default=5)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.timeout_seconds <= 0:
        parser.error("--timeout-seconds must be positive")
    return run_json_report_command(
        lambda: audit_extension(
            settings=load_settings(args.env_file),
            thingsboard_config=args.thingsboard_config,
            not_before=args.not_before,
            timeout_seconds=args.timeout_seconds,
        ),
        output_path=args.report,
        failure_prefix="EM500 DR2 extension audit failed",
        handled_errors=(grpc.RpcError, OSError, ValueError),
        exit_code=lambda report: 0 if report["result"] == "both-dr2-uplinks-confirmed" else 1,
    )


__all__ = ["audit_extension", "main"]


if __name__ == "__main__":
    raise SystemExit(main())
