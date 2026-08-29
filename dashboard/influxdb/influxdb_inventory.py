#!/usr/bin/env python3
"""Write a redacted InfluxDB bucket inventory through direct owners."""

from __future__ import annotations

import argparse

from dashboard.inventory_command import (
    add_inventory_config_argument as _add_inventory_config_argument,
)
from dashboard.inventory_command import (
    build_summary_inventory_command as _build_summary_inventory_command,
)
from dashboard.influxdb.influxdb_bucket_inventory import (
    collect_inventory as _collect_inventory,
)
from dashboard.influxdb.influxdb_inventory_summary import print_summary as _print_summary
from dashboard.influxdb.influxdb_auth import INFLUXDB_CREDENTIALS_PATH


_parser = argparse.ArgumentParser()
_add_inventory_config_argument(
    _parser,
    default=INFLUXDB_CREDENTIALS_PATH,
)
_parser.add_argument("--range-start", default="-90d")
main = _build_summary_inventory_command(
    _parser,
    lambda args: _collect_inventory(args.config, args.range_start),
    lambda inventory: _print_summary(inventory),
    failure_label="InfluxDB inventory probe",
)


__all__ = ["main"]


if __name__ == "__main__":
    raise SystemExit(main())
