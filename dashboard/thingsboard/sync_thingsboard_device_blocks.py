#!/usr/bin/env python3
"""Preview and run normalized vineyard block synchronization for ThingsBoard.

This command composes the checked-in GIS mapping, authenticated device snapshot, direct live
identity projection, pure typed plan, operator preview rendering, and optional write execution.
Inventory, planning, preview, and mutation mechanics stay in their direct owners.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError

from scripts.json_helpers import load_json_object
import dashboard.thingsboard.thingsboard_device_block_sync_inventory as _sync_inventory
import dashboard.thingsboard.thingsboard_device_block_sync_preview as _sync_preview
from dashboard.thingsboard.thingsboard_device_block_sync_execution import (
    apply_device_block_updates,
)
from dashboard.thingsboard.thingsboard_device_block_sync_plan import (
    collect_updates,
    select_devices_by_name,
)
from dashboard.thingsboard.thingsboard_device_queries import load_device_snapshot
from dashboard.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MAPPING_PATH = REPO_ROOT / "dashboard" / "device_block_map.json"
DEFAULT_CONFIG_PATH = REPO_ROOT / THINGSBOARD_CREDENTIALS_PATH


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
        live_devices = _sync_inventory.collect_live_device_identities(snapshot)
        live_devices = select_devices_by_name(live_devices, args.device_name)
        updates, unmatched_devices = collect_updates(
            mapping,
            live_devices,
        )
    except (HTTPError, URLError, OSError, ValueError) as exc:
        print(f"ThingsBoard block sync failed: {exc}", file=sys.stderr)
        return 1

    print("\n".join(_sync_preview.render_device_block_sync_plan(updates, unmatched_devices)))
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
