#!/usr/bin/env python3
"""Write a redacted InfluxDB bucket inventory through direct owners."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError

from dashboard.influxdb.influxdb_bucket_inventory import (
    collect_inventory as _collect_inventory,
)
from dashboard.influxdb.influxdb_inventory_summary import print_summary as _print_summary
from scripts.json_helpers import write_json
from dashboard.influxdb.influxdb_common import INFLUXDB_CREDENTIALS_PATH


def main() -> int:
    """Run the CLI inventory probe and return a process-style exit code."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default=INFLUXDB_CREDENTIALS_PATH,
        type=Path,
    )
    parser.add_argument("--range-start", default="-90d")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    try:
        inventory = _collect_inventory(args.config, args.range_start)
    except (HTTPError, URLError, OSError, ValueError) as exc:
        print(f"InfluxDB inventory probe failed: {exc}", file=sys.stderr)
        return 1

    _print_summary(inventory)
    if args.output:
        write_json(args.output, inventory)
    return 0


__all__ = ["main"]


if __name__ == "__main__":
    raise SystemExit(main())
