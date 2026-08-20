#!/usr/bin/env python3
"""Write the redacted InfluxDB variable inventory through direct owners."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError

from dashboard.influxdb.influxdb_variable_inventory import (
    collect_inventory as _collect_inventory,
)
from dashboard.influxdb.influxdb_variable_markdown import (
    render_variables_markdown as _render_variables_markdown,
)
from scripts.json_helpers import write_json
from dashboard.influxdb.influxdb_common import INFLUXDB_CREDENTIALS_PATH


def main() -> int:
    """Run the CLI variable probe and return a process-style exit code."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default=INFLUXDB_CREDENTIALS_PATH,
        type=Path,
    )
    parser.add_argument("--bucket", default="ihv")
    parser.add_argument("--range-start", default="-365d")
    parser.add_argument("--json-output", type=Path)
    parser.add_argument("--variables-output", type=Path)
    args = parser.parse_args()

    try:
        inventory = _collect_inventory(args.config, args.bucket, args.range_start)
    except (HTTPError, URLError, OSError, ValueError) as exc:
        print(f"InfluxDB variable probe failed: {exc}", file=sys.stderr)
        return 1

    if args.json_output:
        write_json(args.json_output, inventory)
    rendered = _render_variables_markdown(inventory)
    if args.variables_output:
        args.variables_output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


__all__ = ["main"]


if __name__ == "__main__":
    raise SystemExit(main())
