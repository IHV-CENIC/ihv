#!/usr/bin/env python3
"""Generate a ThingsBoard device health dashboard export from live template data."""

from __future__ import annotations

import argparse
from pathlib import Path

from dashboard.thingsboard.thingsboard_device_health_generation import (
    generate_dashboard as generate_device_health_dashboard,
)
from scripts.json_helpers import load_json_object, write_json


def main() -> int:
    """Parse CLI arguments and write the generated device-health dashboard JSON."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--telemetry-inventory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    template = load_json_object(args.template)
    telemetry_inventory = load_json_object(args.telemetry_inventory)
    generated = generate_device_health_dashboard(template, telemetry_inventory)
    write_json(args.output, generated, create_parents=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
