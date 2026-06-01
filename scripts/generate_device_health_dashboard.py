#!/usr/bin/env python3
"""Generate a ThingsBoard device health dashboard export from live template data."""

from __future__ import annotations

import argparse
import copy
import sys
import uuid
from pathlib import Path
from typing import Any, TypedDict

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.thingsboard_dashboard_helpers import (
    first_datakey,
    first_datasource,
    first_layout_payload,
    first_widget_payload,
)
from scripts.json_helpers import load_json_object, write_json


class MetricSpec(TypedDict):
    """Configuration for one generated device-health dashboard metric widget."""

    title: str
    keys: list[str]
    units: str
    decimals: int


COLOR_PALETTE = [
    "#1F6BDD",
    "#4CAF50",
    "#F44336",
    "#FF9800",
    "#9C27B0",
    "#009688",
    "#795548",
    "#607D8B",
    "#3F51B5",
    "#8BC34A",
    "#E91E63",
    "#FFC107",
]


METRIC_SPECS: list[MetricSpec] = [
    {
        "title": "Battery Level",
        "keys": ["status_battery_level"],
        "units": "%",
        "decimals": 0,
    },
    {
        "title": "Battery Telemetry",
        "keys": ["data_BAT", "data_battery"],
        "units": "%",
        "decimals": 0,
    },
    {
        "title": "Battery Voltage",
        "keys": ["data_BatV"],
        "units": "V",
        "decimals": 2,
    },
    {
        "title": "RSSI",
        "keys": ["rssi"],
        "units": "dBm",
        "decimals": 0,
    },
    {
        "title": "SNR",
        "keys": ["snr"],
        "units": "dB",
        "decimals": 1,
    },
    {
        "title": "Link Margin",
        "keys": ["status_margin"],
        "units": "dB",
        "decimals": 1,
    },
    {
        "title": "Frame Counter",
        "keys": ["f_cnt"],
        "units": "",
        "decimals": 0,
    },
    {
        "title": "Device Status",
        "keys": ["data_device_status"],
        "units": "",
        "decimals": 0,
    },
]


def widget_id_for_metric(title: str) -> str:
    """Derive a stable widget UUID for one metric title."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"ihv-device-health-{title}"))


def select_devices(
    devices: list[dict[str, Any]],
    candidate_keys: list[str],
) -> list[tuple[dict[str, Any], str]]:
    """Select devices that expose at least one candidate telemetry key for a metric."""
    selected: list[tuple[dict[str, Any], str]] = []
    for device in sorted(devices, key=lambda item: str(item.get("name", ""))):
        keys = device.get("timeseries_keys")
        if not isinstance(keys, list):
            continue
        key_set = {value for value in keys if isinstance(value, str)}
        for key_name in candidate_keys:
            if key_name in key_set:
                selected.append((device, key_name))
                break
    return selected


def build_data_key(
    template: dict[str, Any],
    *,
    key_name: str,
    label: str,
    color: str,
    units: str,
    decimals: int,
) -> dict[str, Any]:
    """Clone the template data-key payload with metric-specific display settings.

    Delegates to :func:`scripts.thingsboard_metric_dashboard_generation.build_data_key`.
    """
    from scripts.thingsboard_metric_dashboard_generation import (
        build_data_key as shared_build_data_key,
    )

    return shared_build_data_key(
        template,
        key_name=key_name,
        label=label,
        color=color,
        units=units,
        decimals=decimals,
    )


def build_datasource(
    template: dict[str, Any],
    *,
    device_id: str,
    device_name: str,
    data_key: dict[str, Any],
) -> dict[str, Any]:
    """Clone one template datasource for a specific device and metric data key."""
    datasource = copy.deepcopy(template)
    datasource["name"] = device_name
    datasource["deviceId"] = device_id
    datasource["dataKeys"] = [data_key]
    return datasource


def configure_widget(
    template_widget: dict[str, Any],
    template_datasource: dict[str, Any],
    template_datakey: dict[str, Any],
    spec: MetricSpec,
    selected_devices: list[tuple[dict[str, Any], str]],
    widget_id: str,
) -> dict[str, Any]:
    """Clone and populate one metric widget using the selected device telemetry keys."""
    widget = copy.deepcopy(template_widget)
    widget["sizeX"] = 12
    widget["sizeY"] = 6
    widget["row"] = 0
    widget["col"] = 0
    widget["id"] = widget_id

    config = widget.get("config")
    if not isinstance(config, dict):
        raise ValueError("Template widget config is missing")
    config["title"] = spec["title"]
    config["titleIcon"] = "monitor_heart"
    config["showTitle"] = True
    settings = config.get("settings")
    if isinstance(settings, dict):
        legend = settings.get("legendConfig")
        if isinstance(legend, dict):
            legend["direction"] = "row"
            legend["position"] = "bottom"
            legend["showAvg"] = False
            legend["showLatest"] = True
        y_axis = settings.get("yAxis")
        if isinstance(y_axis, dict):
            y_axis["label"] = spec["units"]

    datasources: list[dict[str, Any]] = []
    for index, (device, key_name) in enumerate(selected_devices):
        device_name = str(device.get("name", "unknown-device"))
        device_id = str(device.get("id", ""))
        color = COLOR_PALETTE[index % len(COLOR_PALETTE)]
        datasources.append(
            build_datasource(
                template_datasource,
                device_id=device_id,
                device_name=device_name,
                data_key=build_data_key(
                    template_datakey,
                    key_name=key_name,
                    label=device_name,
                    color=color,
                    units=str(spec["units"]),
                    decimals=int(spec["decimals"]),
                ),
            )
        )
    config["datasources"] = datasources
    return widget


def build_layout(widget_id: str, index: int) -> dict[str, Any]:
    """Return the grid position for one generated widget in the two-column layout."""
    row = (index // 2) * 6
    col = (index % 2) * 12
    return {
        "sizeX": 12,
        "sizeY": 6,
        "mobileHeight": None,
        "row": row,
        "col": col,
    }


def generate_dashboard(
    template: dict[str, Any],
    telemetry_inventory: dict[str, Any],
) -> dict[str, Any]:
    """Generate a full device-health dashboard export from a template and inventory."""
    configuration = template.get("configuration")
    if not isinstance(configuration, dict):
        raise ValueError("Template dashboard configuration is missing")
    devices = telemetry_inventory.get("devices")
    if not isinstance(devices, list):
        raise ValueError("Telemetry inventory devices are missing")

    first_widget_id, template_widget = first_widget_payload(configuration)
    template_layout = first_layout_payload(configuration, first_widget_id)
    template_datasource = first_datasource(template_widget)
    template_datakey = first_datakey(template_datasource)

    generated_configuration = copy.deepcopy(configuration)
    if not isinstance(generated_configuration, dict):
        raise ValueError("Generated dashboard configuration is not an object")

    generated = {
        "title": "Device Health",
        "image": None,
        "mobileHide": False,
        "mobileOrder": None,
        "configuration": generated_configuration,
        "name": "Device Health",
        "resources": None,
    }
    generated_configuration["description"] = (
        "Fleet health dashboard for battery, uplink quality, and device status telemetry."
    )
    settings = generated_configuration.get("settings")
    if isinstance(settings, dict):
        settings["showEntitiesSelect"] = False

    widget_map: dict[str, Any] = {}
    layout_map: dict[str, Any] = {}

    for index, spec in enumerate(METRIC_SPECS):
        selected_devices = select_devices(devices, spec["keys"])
        if not selected_devices:
            continue
        current_widget_id = widget_id_for_metric(spec["title"])
        widget_map[current_widget_id] = configure_widget(
            template_widget,
            template_datasource,
            template_datakey,
            spec,
            selected_devices,
            current_widget_id,
        )
        layout = copy.deepcopy(template_layout)
        layout.update(build_layout(current_widget_id, index))
        layout_map[current_widget_id] = layout

    generated_configuration["widgets"] = widget_map
    states = generated_configuration.get("states")
    if not isinstance(states, dict):
        raise ValueError("Template dashboard states are missing")
    default_state = states.get("default")
    if not isinstance(default_state, dict):
        raise ValueError("Template dashboard default state is missing")
    default_state["name"] = "Device Health"
    layouts = default_state.get("layouts")
    if not isinstance(layouts, dict):
        raise ValueError("Template dashboard layouts are missing")
    main_layout = layouts.get("main")
    if not isinstance(main_layout, dict):
        raise ValueError("Template dashboard main layout is missing")
    main_layout["widgets"] = layout_map
    return generated


def main() -> int:
    """Parse CLI arguments and write the generated device-health dashboard JSON."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--telemetry-inventory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    template = load_json_object(args.template)
    telemetry_inventory = load_json_object(args.telemetry_inventory)
    generated = generate_dashboard(template, telemetry_inventory)
    write_json(args.output, generated)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
