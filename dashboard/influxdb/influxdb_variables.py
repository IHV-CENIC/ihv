#!/usr/bin/env python3
"""Write the redacted InfluxDB variable inventory through direct owners."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from dashboard.variable_inventory_command import (
    run_variable_inventory_cli as _run_variable_inventory_cli,
)
from dashboard.influxdb.influxdb_variable_inventory import (
    collect_inventory as _collect_inventory,
)
from dashboard.influxdb.influxdb_variable_markdown import (
    render_variables_markdown as _render_variables_markdown,
)
from dashboard.influxdb.influxdb_common import INFLUXDB_CREDENTIALS_PATH


def main(argv: Sequence[str] | None = None) -> int:
    """Run the InfluxDB variable probe through the shared command owner.

    Args:
        argv: Optional command arguments. Process arguments are used when omitted.

    Returns:
        Zero after a successful probe, or one after a handled collection failure.
    """

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default=INFLUXDB_CREDENTIALS_PATH,
        type=Path,
    )
    parser.add_argument("--bucket", default="ihv")
    parser.add_argument("--range-start", default="-365d")
    return _run_variable_inventory_cli(
        parser,
        lambda args: _collect_inventory(args.config, args.bucket, args.range_start),
        _render_variables_markdown,
        failure_label="InfluxDB variable probe",
        argv=argv,
    )


__all__ = ["main"]


if __name__ == "__main__":
    raise SystemExit(main())
