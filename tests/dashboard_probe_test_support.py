"""Shared bootstrap helpers for split dashboard probe regression modules."""

from __future__ import annotations

from pathlib import Path
import runpy

from scripts.thingsboard_variable_summary import (
    render_markdown as render_thingsboard_markdown,
    summarize_dashboard as summarize_thingsboard_dashboard,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
THINGSBOARD_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "scripts" / "thingsboard_variables.py")
)
THINGSBOARD_INVENTORY_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "scripts" / "thingsboard_inventory.py")
)
INFLUX_VARIABLES_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "scripts" / "influxdb_variables.py")
)
INFLUX_INVENTORY_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "scripts" / "influxdb_inventory.py")
)

collect_thingsboard_inventory = THINGSBOARD_GLOBALS["collect_inventory"]
normalize_thingsboard_base_url = THINGSBOARD_GLOBALS["normalize_base_url"]
collect_thingsboard_access_inventory = THINGSBOARD_INVENTORY_GLOBALS["collect_inventory"]
inventory_fetch_dashboards = THINGSBOARD_INVENTORY_GLOBALS["fetch_dashboards"]
basic_influxdb_inventory_auth_header = INFLUX_INVENTORY_GLOBALS["basic_auth_header"]
influxdb_inventory_api_flux_query = INFLUX_INVENTORY_GLOBALS["api_flux_query"]
build_influxdb_inventory_auth_headers = INFLUX_INVENTORY_GLOBALS["build_auth_headers"]
build_influxdb_inventory_ssl_context = INFLUX_INVENTORY_GLOBALS["build_ssl_context"]
influxdb_inventory_measurement_names = INFLUX_INVENTORY_GLOBALS["measurement_names"]
load_influxdb_inventory_config = INFLUX_INVENTORY_GLOBALS["load_config"]
render_influxdb_variables_markdown = INFLUX_VARIABLES_GLOBALS["render_variables_markdown"]
basic_influxdb_variables_auth_header = INFLUX_VARIABLES_GLOBALS["basic_auth_header"]
influxdb_variables_api_flux_query = INFLUX_VARIABLES_GLOBALS["api_flux_query"]
build_influxdb_variables_auth_headers = INFLUX_VARIABLES_GLOBALS["build_auth_headers"]
build_influxdb_variables_ssl_context = INFLUX_VARIABLES_GLOBALS["build_ssl_context"]
influxdb_variables_measurements = INFLUX_VARIABLES_GLOBALS["measurements"]
load_influxdb_variables_config = INFLUX_VARIABLES_GLOBALS["load_config"]
normalize_influxdb_variables_base_url = INFLUX_VARIABLES_GLOBALS["normalize_base_url"]
is_system_tag = INFLUX_VARIABLES_GLOBALS["is_system_tag"]
normalize_influxdb_inventory_base_url = INFLUX_INVENTORY_GLOBALS["normalize_base_url"]
print_influxdb_summary = INFLUX_INVENTORY_GLOBALS["print_summary"]
