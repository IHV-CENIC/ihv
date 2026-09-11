#!/usr/bin/env python3
"""Write the redacted InfluxDB variable inventory through direct owners."""

from __future__ import annotations

import argparse

from sensors.inventory_command import (
    add_inventory_config_argument as _add_inventory_config_argument,
)
from sensors.inventory_command import (
    build_variable_inventory_command as _build_variable_inventory_command,
)
from sensors.influxdb.influxdb_variable_inventory import (
    collect_inventory as _collect_inventory,
)
from sensors.influxdb.influxdb_variable_markdown import (
    render_variables_markdown as _render_variables_markdown,
)
from sensors.influxdb.influxdb_auth import INFLUXDB_CREDENTIALS_PATH


_parser = argparse.ArgumentParser()
_add_inventory_config_argument(
    _parser,
    default=INFLUXDB_CREDENTIALS_PATH,
)
_parser.add_argument("--bucket", default="ihv")
_parser.add_argument("--range-start", default="-365d")
main = _build_variable_inventory_command(
    _parser,
    lambda args: _collect_inventory(args.config, args.bucket, args.range_start),
    lambda inventory: _render_variables_markdown(inventory),
    failure_label="InfluxDB variable probe",
)


__all__ = ["main"]


if __name__ == "__main__":
    raise SystemExit(main())
