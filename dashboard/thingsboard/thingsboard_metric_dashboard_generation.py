"""Shared helpers for grouped ThingsBoard metric dashboard generation."""

from __future__ import annotations

import copy
import uuid
from dataclasses import dataclass
from typing import Any

from dashboard.thingsboard.thingsboard_grouped_layout_helpers import widget_title
from dashboard.thingsboard.thingsboard_soil_dashboard_helpers import (
    label_without_block,
    widget_group_for_block,
)

METRIC_ORDER = ("soil", "matric", "co2")
COLOR_PALETTE = ["#2196F3", "#4CAF50", "#FF9800", "#9C27B0"]


@dataclass
class DeviceEntry:
    """Live device metadata needed to place one widget in the grouped dashboard."""

    device_id: str
    device_name: str
    key_names: set[str]
    block: str
    slope: str
    label: str | None
    metric: str


def metric_for_keys(key_names: set[str]) -> str | None:
    """Classify a live device into the primary metric family used by this dashboard."""
    if "data_co2" in key_names:
        return "co2"
    if "matric_potential" in key_names:
        return "matric"
    if "data_water_SOIL1" in key_names or "data_water_SOIL" in key_names:
        return "soil"
    return None


def legend_prefix(entry: DeviceEntry) -> str:
    """Build a datasource legend prefix without the block suffix."""
    base = entry.label or entry.device_name
    return label_without_block(base, entry.block)


def device_entries(
    telemetry_inventory: dict[str, Any],
    mapping: dict[str, Any],
) -> list[DeviceEntry]:
    """Resolve live telemetry devices to block/slope-aware dashboard entries."""
    devices = telemetry_inventory.get("devices")
    if not isinstance(devices, list):
        raise ValueError("Telemetry inventory devices are missing")
    by_device_name = mapping.get("by_device_name")
    if not isinstance(by_device_name, dict):
        raise ValueError("Device block map is missing by_device_name")

    entries: list[DeviceEntry] = []
    for device in devices:
        if not isinstance(device, dict):
            continue
        device_name = device.get("name")
        device_id = device.get("id")
        timeseries_keys = device.get("timeseries_keys")
        if not isinstance(device_name, str) or not isinstance(device_id, str):
            continue
        if not isinstance(timeseries_keys, list):
            continue
        key_names = {key for key in timeseries_keys if isinstance(key, str)}
        metric = metric_for_keys(key_names)
        if metric is None:
            continue

        mapped = by_device_name.get(device_name)
        if not isinstance(mapped, dict):
            continue
        block = mapped.get("block")
        slope = mapped.get("slope")
        if not isinstance(block, str) or not block:
            continue
        if not isinstance(slope, str) or not slope:
            continue
        label = mapped.get("label")
        entries.append(
            DeviceEntry(
                device_id=device_id,
                device_name=device_name,
                key_names=key_names,
                block=block,
                slope=slope,
                label=label if isinstance(label, str) and label else None,
                metric=metric,
            )
        )
    return entries


def grouped_entries(
    entries: list[DeviceEntry],
    *,
    group_by_slope: bool,
) -> dict[Any, list[DeviceEntry]]:
    """Group devices either by block/slope or by block only."""
    grouped: dict[Any, list[DeviceEntry]] = {}
    if group_by_slope:
        for entry in entries:
            slope_key = (widget_group_for_block(entry.block), entry.slope)
            grouped.setdefault(slope_key, []).append(entry)
    else:
        for entry in entries:
            block_key = widget_group_for_block(entry.block)
            grouped.setdefault(block_key, []).append(entry)
    return grouped


def widget_id_for_group(block: str, slope: str | None = None) -> str:
    """Return a deterministic widget id for one widget."""
    if slope is not None:
        return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"ihv-{block}-{slope}"))
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"ihv-{block}"))


def build_data_key(
    template: dict[str, Any],
    *,
    key_name: str,
    label: str,
    color: str,
    units: str,
    decimals: int,
) -> dict[str, Any]:
    """Clone a template datakey and point it at a concrete telemetry key."""
    data_key = copy.deepcopy(template)
    data_key["name"] = key_name
    data_key["label"] = label
    data_key["color"] = color
    data_key["units"] = units
    data_key["decimals"] = decimals
    data_key.pop("_hash", None)
    return data_key


def soil_data_keys(
    template_datakey: dict[str, Any],
    entry: DeviceEntry,
) -> list[dict[str, Any]]:
    """Build soil-moisture datakeys for either single-depth or quad-depth devices."""
    if "data_water_SOIL1" in entry.key_names:
        keys = []
        for index, color in enumerate(COLOR_PALETTE, start=1):
            key_name = f"data_water_SOIL{index}"
            if key_name not in entry.key_names:
                continue
            keys.append(
                build_data_key(
                    template_datakey,
                    key_name=key_name,
                    label=f"Depth {index}",
                    color=color,
                    units="%",
                    decimals=2,
                )
            )
        return keys

    return [
        build_data_key(
            template_datakey,
            key_name="data_water_SOIL",
            label="Soil Moisture",
            color=COLOR_PALETTE[0],
            units="%",
            decimals=2,
        )
    ]


def metric_data_keys(
    template_datakey: dict[str, Any],
    metric: str,
    entry: DeviceEntry,
) -> list[dict[str, Any]]:
    """Build the datakey list for one metric widget."""
    if metric == "soil":
        return soil_data_keys(template_datakey, entry)
    if metric == "matric":
        return [
            build_data_key(
                template_datakey,
                key_name="matric_potential",
                label="Matric Potential",
                color=COLOR_PALETTE[0],
                units="kPa",
                decimals=2,
            )
        ]
    if metric == "co2":
        return [
            build_data_key(
                template_datakey,
                key_name="data_co2",
                label="CO2",
                color=COLOR_PALETTE[3],
                units="ppm",
                decimals=0,
            )
        ]
    raise ValueError(f"Unsupported metric {metric}")


def build_datasource(
    template: dict[str, Any],
    *,
    entry: DeviceEntry,
    data_keys: list[dict[str, Any]],
) -> dict[str, Any]:
    """Clone a template datasource and point it at a concrete live device."""
    datasource = copy.deepcopy(template)
    prefix = legend_prefix(entry)
    datasource["name"] = prefix
    datasource["deviceId"] = entry.device_id

    prefixed_keys: list[dict[str, Any]] = []
    for data_key in data_keys:
        prefixed_key = copy.deepcopy(data_key)
        label = prefixed_key.get("label")
        if not isinstance(label, str) or not label:
            key_name = prefixed_key.get("name")
            label = key_name if isinstance(key_name, str) else "value"
        prefixed_key["label"] = f"{prefix}: {label}"
        prefixed_keys.append(prefixed_key)
    datasource["dataKeys"] = prefixed_keys
    return datasource


def entry_sort_key(entry: DeviceEntry) -> tuple[int, str, str]:
    """Return a stable display order for datasources inside one widget."""
    return (METRIC_ORDER.index(entry.metric), legend_prefix(entry), entry.device_name)


def configure_widget(
    template_widget: dict[str, Any],
    template_datasource: dict[str, Any],
    template_datakey: dict[str, Any],
    *,
    block: str,
    slope: str | None,
    entries: list[DeviceEntry],
    widget_id: str,
    widget_size: tuple[int, int],
    group_by_slope: bool,
) -> dict[str, Any]:
    """Build one grouped widget."""
    widget = copy.deepcopy(template_widget)
    size_x, size_y = widget_size
    widget["sizeX"] = size_x
    widget["sizeY"] = size_y
    widget["row"] = 0
    widget["col"] = 0
    widget["id"] = widget_id

    config = widget.get("config")
    if not isinstance(config, dict):
        raise ValueError("Template widget config is missing")

    config["title"] = widget_title(
        block,
        slope,
        group_by_slope=group_by_slope,
    )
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
            y_axis["label"] = ""

    config["datasources"] = [
        build_datasource(
            template_datasource,
            entry=entry,
            data_keys=metric_data_keys(template_datakey, entry.metric, entry),
        )
        for entry in sorted(entries, key=entry_sort_key)
    ]
    return widget


def layout_payload(
    template_layout: dict[str, Any],
    *,
    row: int,
    col: int,
    size_x: int,
    size_y: int,
) -> dict[str, Any]:
    """Clone a template layout cell and move it into the grouped grid."""
    layout = copy.deepcopy(template_layout)
    layout.update(
        {
            "sizeX": size_x,
            "sizeY": size_y,
            "mobileHeight": None,
            "row": row,
            "col": col,
        }
    )
    return layout
