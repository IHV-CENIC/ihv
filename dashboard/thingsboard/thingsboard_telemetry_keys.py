#!/usr/bin/env python3
"""Run the ThingsBoard telemetry-key inventory command.

Report assembly belongs to ``thingsboard_telemetry_inventory``; telemetry-key reads belong to
``thingsboard_telemetry_snapshot_reads`` and inventory reads to
``thingsboard_device_queries``. This module is intentionally limited to command-line parsing,
output formatting, and exit behavior.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

from scripts.json_helpers import write_json
from dashboard.thingsboard.thingsboard_telemetry_inventory import (
    collect_telemetry_inventory as _collect_telemetry_inventory,
)
from dashboard.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


def print_summary(inventory: dict[str, Any]) -> None:
    """Print a concise summary of the collected telemetry-key inventory."""
    print(f"ThingsBoard base URL: {inventory['base_url']}")
    print(f"Auth mode: {inventory['auth_mode']}")
    print(f"Device count: {inventory['device_count']}")
    print("Global keys:")
    for key in inventory.get("global_timeseries_keys", []):
        print(f"- {key}")


def main() -> int:
    """Parse CLI arguments, collect telemetry keys, and optionally write JSON output."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default=THINGSBOARD_CREDENTIALS_PATH,
        type=Path,
    )
    parser.add_argument("--page-size", default=100, type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    try:
        inventory = _collect_telemetry_inventory(args.config, args.page_size)
    except (HTTPError, URLError, OSError, ValueError) as exc:
        print(f"ThingsBoard telemetry key probe failed: {exc}", file=sys.stderr)
        return 1

    print_summary(inventory)
    if args.output:
        write_json(args.output, inventory)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
