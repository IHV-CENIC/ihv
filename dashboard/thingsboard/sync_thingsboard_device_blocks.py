#!/usr/bin/env python3
"""Preview and run normalized vineyard block synchronization for ThingsBoard.

This command composes the checked-in GIS mapping, authenticated device snapshot, pure typed
plan, operator preview, and optional write execution. Selection policy and authenticated
mutation mechanics stay in their direct owners.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError

from scripts.json_helpers import load_json_object
from GIS.scripts.sensor_inventory_policy import is_ignored_sensor_identity
from dashboard.thingsboard.thingsboard_device_block_sync_execution import (
    apply_device_block_updates,
)
from dashboard.thingsboard.thingsboard_device_block_sync_plan import (
    DeviceBlockUpdate,
    collect_updates,
    select_devices_by_name,
)
from dashboard.thingsboard.thingsboard_device_queries import (
    device_id,
    device_name,
    fetch_device_attributes,
    load_device_snapshot,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MAPPING_PATH = REPO_ROOT / "dashboard" / "device_block_map.json"
DEFAULT_CONFIG_PATH = REPO_ROOT / "dashboard" / "thingsboard-credentials.secret.yaml"
IDENTITY_ATTRIBUTE_KEYS = ("dev_eui",)


def print_plan(updates: Sequence[DeviceBlockUpdate], unmatched_devices: list[str]) -> None:
    """Print a dry-run summary of the pending attribute and label updates.

    Args:
        updates: Typed device updates produced by the GIS-to-ThingsBoard sync plan.
        unmatched_devices: Live device names that have no entry in the checked-in mapping.
    """
    print(f"Matched devices: {len(updates)}")
    print(f"Unmatched live devices: {len(unmatched_devices)}")
    if updates:
        cleanup_keys = updates[0].attribute_delete_keys
        if cleanup_keys:
            print(
                "SERVER_SCOPE keys to delete before write: "
                + ", ".join(str(key) for key in cleanup_keys)
            )
    for update in updates:
        attrs = update.attributes
        extra = ""
        if update.entity_label:
            extra += f", entity_label={update.entity_label!r}"
        if update.entity_description:
            extra += f", entity_description={update.entity_description!r}"
        if attrs.get("slope"):
            extra += f", slope={attrs['slope']!r}"
        if attrs.get("fix"):
            extra += f", fix={attrs['fix']!r}"
        if attrs.get("latitude") is not None and attrs.get("longitude") is not None:
            extra += f", latitude={attrs['latitude']!r}, longitude={attrs['longitude']!r}"
        if attrs.get("altitude_asl_m") is not None:
            extra += f", altitude_asl_m={attrs['altitude_asl_m']!r}"
        print(f"- {update.device_name}: block={attrs.get('block')!r}" + extra)
    if unmatched_devices:
        print("Unmatched live devices:")
        for name in unmatched_devices:
            print(f"- {name}")


def main() -> int:
    """Parse arguments, preview the sync plan, and optionally apply it to ThingsBoard.

    Returns:
        Zero after a preview or successful apply, or one when inventory discovery, planning, or
        an API request fails.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--mapping", type=Path, default=DEFAULT_MAPPING_PATH)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument(
        "--device-name",
        action="append",
        default=[],
        help="Limit the preview or write to one live device name; repeat as needed.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write attributes into ThingsBoard. Without this flag, only print the plan.",
    )
    args = parser.parse_args()

    try:
        mapping = load_json_object(args.mapping)
        snapshot = load_device_snapshot(args.config, args.page_size)
        session = snapshot.session
        live_devices = []
        for info in snapshot.device_infos:
            current_device_id = device_id(info)
            current_device_name = device_name(info)
            if current_device_id and current_device_name:
                attributes = fetch_device_attributes(
                    session,
                    current_device_id=current_device_id,
                    keys=IDENTITY_ATTRIBUTE_KEYS,
                )
                live_devices.append(
                    {
                        "id": current_device_id,
                        "name": current_device_name,
                        "dev_eui": str(attributes.get("dev_eui") or "").lower(),
                    }
                )
        live_devices = [
            device
            for device in live_devices
            if not is_ignored_sensor_identity(
                device_name=device["name"],
                dev_eui=device["dev_eui"],
            )
        ]
        live_devices = select_devices_by_name(live_devices, args.device_name)
        updates, unmatched_devices = collect_updates(
            mapping,
            live_devices,
        )
    except (HTTPError, URLError, OSError, ValueError) as exc:
        print(f"ThingsBoard block sync failed: {exc}", file=sys.stderr)
        return 1

    print_plan(updates, unmatched_devices)
    if not args.apply:
        print("Dry run only. Re-run with --apply to write SERVER_SCOPE attributes.")
        return 0

    try:
        apply_device_block_updates(session, updates)
    except (HTTPError, URLError, OSError, ValueError) as exc:
        print(f"ThingsBoard block sync write failed: {exc}", file=sys.stderr)
        return 1

    print("Applied SERVER_SCOPE block attributes successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
