#!/usr/bin/env python3
"""Run the ThingsBoard telemetry-key inventory command.

Report assembly belongs to ``thingsboard_telemetry_inventory``; telemetry-key reads belong to
``thingsboard_telemetry_snapshot_reads`` and inventory reads to
``thingsboard_device_queries``. This module is intentionally limited to summary formatting and
delegating its collector to the shared inventory command owner.
"""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.thingsboard_telemetry_inventory import (
    collect_telemetry_inventory as _collect_telemetry_inventory,
)
from dashboard.thingsboard.thingsboard_inventory_command import (
    run_inventory_cli as _run_inventory_cli,
)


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
    return _run_inventory_cli(
        _collect_telemetry_inventory,
        print_summary,
        failure_label="ThingsBoard telemetry key probe",
    )


if __name__ == "__main__":
    raise SystemExit(main())
