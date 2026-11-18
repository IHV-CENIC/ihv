#!/usr/bin/env python3
"""Run the ThingsBoard telemetry-key inventory command.

Report assembly belongs to ``thingsboard_telemetry_inventory``; telemetry-key reads belong to
``thingsboard_telemetry_snapshot_reads`` and inventory reads to
``thingsboard_device_queries``. This module is intentionally limited to summary formatting and
delegating its collector to the shared inventory command owner.
"""

from __future__ import annotations

import argparse
from typing import Any

from sensors.inventory.inventory_command import (
    add_inventory_config_argument as _add_inventory_config_argument,
)
from sensors.inventory.inventory_command import (
    build_summary_inventory_command as _build_summary_inventory_command,
)
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH
from sensors.thingsboard.thingsboard_telemetry_inventory import (
    collect_telemetry_inventory as _collect_telemetry_inventory,
)


def print_summary(inventory: dict[str, Any]) -> None:
    """Print a concise summary of the collected telemetry-key inventory."""
    print(f"ThingsBoard base URL: {inventory['base_url']}")
    print(f"Auth mode: {inventory['auth_mode']}")
    print(f"Device count: {inventory['device_count']}")
    print("Global keys:")
    for key in inventory.get("global_timeseries_keys", []):
        print(f"- {key}")


_parser = argparse.ArgumentParser()
_add_inventory_config_argument(
    _parser,
    default=THINGSBOARD_CREDENTIALS_PATH,
)
_parser.add_argument("--page-size", default=100, type=int)
main = _build_summary_inventory_command(
    _parser,
    lambda args: _collect_telemetry_inventory(args.config, args.page_size),
    lambda inventory: print_summary(inventory),
    failure_label="ThingsBoard telemetry key probe",
)


if __name__ == "__main__":
    raise SystemExit(main())
