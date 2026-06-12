"""Shared bootstrap helpers for split dashboard probe regression modules."""

from __future__ import annotations

from pathlib import Path
import runpy



REPO_ROOT = Path(__file__).resolve().parents[1]
THINGSBOARD_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "dashboard" / "thingsboard" / "thingsboard_variables.py")
)
THINGSBOARD_SUMMARY_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "dashboard" / "thingsboard" / "thingsboard_variable_summary.py")
)
THINGSBOARD_INVENTORY_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "dashboard" / "thingsboard" / "thingsboard_inventory.py")
)
INFLUX_VARIABLES_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "dashboard" / "influxdb" / "influxdb_variables.py")
)
INFLUX_INVENTORY_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "dashboard" / "influxdb" / "influxdb_inventory.py")
)
INFLUX_COMMON_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "dashboard" / "influxdb" / "influxdb_common.py")
)

collect_thingsboard_inventory = THINGSBOARD_GLOBALS["collect_inventory"]
render_thingsboard_markdown = THINGSBOARD_SUMMARY_GLOBALS["render_markdown"]
summarize_thingsboard_dashboard = THINGSBOARD_SUMMARY_GLOBALS["summarize_dashboard"]
normalize_thingsboard_base_url = THINGSBOARD_INVENTORY_GLOBALS["normalize_base_url"]
collect_thingsboard_access_inventory = THINGSBOARD_INVENTORY_GLOBALS["collect_inventory"]
inventory_fetch_dashboards = THINGSBOARD_INVENTORY_GLOBALS["fetch_dashboards"]
basic_influxdb_inventory_auth_header = INFLUX_COMMON_GLOBALS["basic_auth_header"]
influxdb_inventory_api_flux_query = INFLUX_COMMON_GLOBALS["api_flux_query"]
build_influxdb_inventory_auth_headers = INFLUX_COMMON_GLOBALS["build_auth_headers"]
build_influxdb_inventory_ssl_context = INFLUX_INVENTORY_GLOBALS["build_ssl_context"]
influxdb_inventory_measurement_names = INFLUX_COMMON_GLOBALS["measurement_names"]
load_influxdb_inventory_config = INFLUX_COMMON_GLOBALS["load_config"]
render_influxdb_variables_markdown = INFLUX_VARIABLES_GLOBALS["render_variables_markdown"]
basic_influxdb_variables_auth_header = INFLUX_COMMON_GLOBALS["basic_auth_header"]
influxdb_variables_api_flux_query = INFLUX_COMMON_GLOBALS["api_flux_query"]
build_influxdb_variables_auth_headers = INFLUX_COMMON_GLOBALS["build_auth_headers"]
build_influxdb_variables_ssl_context = INFLUX_VARIABLES_GLOBALS["build_ssl_context"]
influxdb_variables_measurements = INFLUX_COMMON_GLOBALS["measurement_names"]
load_influxdb_variables_config = INFLUX_COMMON_GLOBALS["load_config"]
normalize_influxdb_variables_base_url = INFLUX_VARIABLES_GLOBALS["normalize_base_url"]
is_system_tag = INFLUX_VARIABLES_GLOBALS["is_system_tag"]
normalize_influxdb_inventory_base_url = INFLUX_INVENTORY_GLOBALS["normalize_base_url"]
print_influxdb_summary = INFLUX_INVENTORY_GLOBALS["print_summary"]
