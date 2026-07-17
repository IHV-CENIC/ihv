"""Build missing quad-device entries for soil-by-block dashboard generation.

This module clones a standard soil datasource, expands numbered quad telemetry
keys, and returns ``WidgetEntry`` records owned by the entry-discovery module.
"""

from __future__ import annotations

import copy
from typing import Any

from dashboard.thingsboard.thingsboard_soil_block_entry_discovery import (
    QUAD_DEVICE_PREFIX as _QUAD_DEVICE_PREFIX,
    SOIL_DEVICE_PREFIX as _SOIL_DEVICE_PREFIX,
    WidgetEntry as _WidgetEntry,
    is_quad_entry as _is_quad_entry,
)
from dashboard.thingsboard.thingsboard_soil_dashboard_helpers import label_without_block
from dashboard.thingsboard.thingsboard_telemetry_helpers import (
    telemetry_devices_by_name,
    telemetry_key_names,
)

QUAD_SENSOR_COUNT = 4


def base_soil_entry(entries: list[_WidgetEntry]) -> _WidgetEntry:
    """Return the standard soil template entry used to clone quad devices.

    Args:
        entries: Existing soil dashboard entries.

    Returns:
        The first standard soil-device entry.

    Raises:
        ValueError: If no standard soil template widget is available.
    """
    for entry in entries:
        if entry.device_name.startswith(_SOIL_DEVICE_PREFIX):
            return entry
    raise ValueError("Template dashboard does not include a standard soil widget")


def build_quad_datasource(
    *,
    base_entry: _WidgetEntry,
    device_id: str,
    quad_label: str,
    block: str,
    timeseries_keys: set[str],
) -> dict[str, Any]:
    """Clone and retarget one standard soil datasource to a quad device.

    Args:
        base_entry: Standard soil template entry to clone.
        device_id: ThingsBoard ID of the quad device.
        quad_label: Human-readable label for the quad device.
        block: Canonical block assigned to the quad device.
        timeseries_keys: Available telemetry keys for the quad device.

    Returns:
        Datasource payload containing only available numbered quad keys.

    Raises:
        ValueError: If the template datasource is malformed or the quad exposes
            none of the expected numbered telemetry keys.
    """
    config = base_entry.widget.get("config")
    if not isinstance(config, dict):
        raise ValueError(f"Widget {base_entry.widget_id} is missing config")
    datasources = config.get("datasources")
    if not isinstance(datasources, list) or not datasources:
        raise ValueError(f"Widget {base_entry.widget_id} has no datasources")
    source = datasources[0]
    if not isinstance(source, dict):
        raise ValueError(f"Widget {base_entry.widget_id} datasource is not an object")

    cloned = copy.deepcopy(source)
    cloned["deviceId"] = device_id
    cloned["name"] = label_without_block(quad_label, block)

    source_data_keys = cloned.get("dataKeys")
    if not isinstance(source_data_keys, list):
        raise ValueError(f"Widget {base_entry.widget_id} dataKeys are missing")

    quad_data_keys: list[dict[str, Any]] = []
    for sensor_index in range(1, QUAD_SENSOR_COUNT + 1):
        for data_key in source_data_keys:
            if not isinstance(data_key, dict):
                continue
            key_name = data_key.get("name")
            if not isinstance(key_name, str) or not key_name:
                continue
            quad_key_name = f"{key_name}{sensor_index}"
            if quad_key_name not in timeseries_keys:
                continue
            quad_data_key = copy.deepcopy(data_key)
            quad_data_key["name"] = quad_key_name
            label = data_key.get("label")
            if not isinstance(label, str) or not label:
                label = key_name
            quad_data_key["label"] = f"Sensor {sensor_index} {label}"
            quad_data_keys.append(quad_data_key)

    if not quad_data_keys:
        raise ValueError(
            f"Quad device {device_id} does not expose expected soil telemetry keys"
        )

    cloned["dataKeys"] = quad_data_keys
    return cloned


def quad_entries(
    *,
    template_entries: list[_WidgetEntry],
    telemetry_inventory: dict[str, Any],
    mapping: dict[str, Any],
) -> list[_WidgetEntry]:
    """Build entries for mapped quad soil devices missing from the template.

    Args:
        template_entries: Supported standard and existing quad template entries.
        telemetry_inventory: Live ThingsBoard device inventory.
        mapping: Device-to-block mapping with ``by_device_name`` entries.

    Returns:
        New quad entries that expose at least one expected numbered telemetry key.

    Raises:
        ValueError: If the device mapping is invalid or the standard template
            datasource required for cloning is malformed.
    """
    by_device_name = mapping.get("by_device_name")
    if not isinstance(by_device_name, dict):
        raise ValueError("Device block map is missing by_device_name")

    devices_by_name = telemetry_devices_by_name(telemetry_inventory)
    present_quad_devices = {
        entry.device_name for entry in template_entries if _is_quad_entry(entry)
    }
    base_entry = base_soil_entry(template_entries)

    results: list[_WidgetEntry] = []
    for device_name, mapped in by_device_name.items():
        if device_name in present_quad_devices:
            continue
        if not isinstance(device_name, str) or not device_name.startswith(_QUAD_DEVICE_PREFIX):
            continue
        if not isinstance(mapped, dict):
            continue

        block = mapped.get("block")
        label = mapped.get("label")
        if not isinstance(block, str) or not block:
            continue
        if not isinstance(label, str) or not label:
            continue

        telemetry_device = devices_by_name.get(device_name)
        if not isinstance(telemetry_device, dict):
            continue
        device_id = telemetry_device.get("id")
        if not isinstance(device_id, str) or not device_id:
            continue

        timeseries_keys = telemetry_key_names(telemetry_device)
        if timeseries_keys is None:
            continue

        widget = copy.deepcopy(base_entry.widget)
        config = widget.get("config")
        if not isinstance(config, dict):
            raise ValueError(f"Widget {base_entry.widget_id} is missing config")
        config["title"] = label
        config["datasources"] = [
            build_quad_datasource(
                base_entry=base_entry,
                device_id=device_id,
                quad_label=label,
                block=block,
                timeseries_keys=timeseries_keys,
            )
        ]
        results.append(
            _WidgetEntry(
                widget_id=f"quad-{device_name}",
                widget=widget,
                device_name=device_name,
                block=block,
                label=label,
                current_title=label,
            )
        )
    return results


__all__ = [
    "QUAD_SENSOR_COUNT",
    "base_soil_entry",
    "build_quad_datasource",
    "quad_entries",
]
