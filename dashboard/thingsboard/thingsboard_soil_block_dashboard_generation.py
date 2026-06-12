"""Widget and datasource helpers for the soil-by-block dashboard generator."""

from __future__ import annotations

import copy
import uuid
from dataclasses import dataclass
from typing import Any

from dashboard.thingsboard.thingsboard_soil_dashboard_helpers import (
    label_without_block,
    widget_group_for_block,
)

SOIL_DEVICE_PREFIX = "SE01-LS-"
QUAD_DEVICE_PREFIX = "SE0X-LS-"
QUAD_SENSOR_COUNT = 4


@dataclass(frozen=True)
class WidgetEntry:
    """Template widget plus the live device and block metadata used to regroup it."""

    widget_id: str
    widget: dict[str, Any]
    device_name: str
    block: str
    label: str | None
    current_title: str


def device_names_by_id(telemetry_inventory: dict[str, Any]) -> dict[str, str]:
    """Build a device-id to device-name lookup from the telemetry inventory."""
    devices = telemetry_inventory.get("devices")
    if not isinstance(devices, list):
        raise ValueError("Telemetry inventory devices are missing")

    result: dict[str, str] = {}
    for device in devices:
        if not isinstance(device, dict):
            continue
        device_id = device.get("id")
        device_name = device.get("name")
        if isinstance(device_id, str) and isinstance(device_name, str):
            result[device_id] = device_name
    return result


def telemetry_devices_by_name(
    telemetry_inventory: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Build a device-name to telemetry-device lookup."""
    devices = telemetry_inventory.get("devices")
    if not isinstance(devices, list):
        raise ValueError("Telemetry inventory devices are missing")

    result: dict[str, dict[str, Any]] = {}
    for device in devices:
        if not isinstance(device, dict):
            continue
        device_name = device.get("name")
        if isinstance(device_name, str) and device_name:
            result[device_name] = device
    return result


def widget_entries(
    template: dict[str, Any],
    telemetry_inventory: dict[str, Any],
    mapping: dict[str, Any],
) -> list[WidgetEntry]:
    """Collect the live device/block metadata for each template widget."""
    configuration = template.get("configuration")
    if not isinstance(configuration, dict):
        raise ValueError("Template dashboard configuration is missing")

    widgets = configuration.get("widgets")
    if not isinstance(widgets, dict) or not widgets:
        raise ValueError("Template dashboard has no widgets")

    by_device_name = mapping.get("by_device_name")
    if not isinstance(by_device_name, dict):
        raise ValueError("Device block map is missing by_device_name")

    names_by_id = device_names_by_id(telemetry_inventory)
    entries: list[WidgetEntry] = []
    for widget_id, widget in widgets.items():
        if not isinstance(widget_id, str) or not isinstance(widget, dict):
            continue
        config = widget.get("config")
        if not isinstance(config, dict):
            raise ValueError(f"Widget {widget_id} is missing config")
        datasources = config.get("datasources")
        if not isinstance(datasources, list) or not datasources:
            raise ValueError(f"Widget {widget_id} has no datasources")
        datasource = datasources[0]
        if not isinstance(datasource, dict):
            raise ValueError(f"Widget {widget_id} datasource is not an object")
        device_id = datasource.get("deviceId")
        if not isinstance(device_id, str):
            raise ValueError(f"Widget {widget_id} datasource is missing deviceId")

        device_name = names_by_id.get(device_id)
        if not isinstance(device_name, str):
            raise ValueError(f"Widget {widget_id} references unknown deviceId {device_id}")

        mapped = by_device_name.get(device_name)
        label: str | None = None
        block = "UNASSIGNED"
        if isinstance(mapped, dict):
            mapped_block = mapped.get("block")
            if isinstance(mapped_block, str) and mapped_block:
                block = mapped_block
            mapped_label = mapped.get("label")
            if isinstance(mapped_label, str) and mapped_label:
                label = mapped_label

        title = config.get("title")
        current_title = title if isinstance(title, str) and title else device_name
        entries.append(
            WidgetEntry(
                widget_id=widget_id,
                widget=widget,
                device_name=device_name,
                block=block,
                label=label,
                current_title=current_title,
            )
        )
    return entries


def ordered_blocks(mapping: dict[str, Any], entries: list[WidgetEntry]) -> list[str]:
    """Return present blocks in the canonical block-map order."""
    present = {entry.block for entry in entries}
    by_block = mapping.get("by_block")
    canonical: list[str] = []
    if isinstance(by_block, dict):
        canonical.extend(block for block in by_block if block in present)
    remaining = sorted(present - set(canonical))
    canonical.extend(remaining)
    return canonical


def ordered_widget_groups(
    mapping: dict[str, Any],
    entries: list[WidgetEntry],
) -> list[str]:
    """Return rendered widget groups in canonical order without duplicates."""
    groups: list[str] = []
    for block in ordered_blocks(mapping, entries):
        group_name = widget_group_for_block(block)
        if group_name not in groups:
            groups.append(group_name)
    return groups


def legend_prefix(entry: WidgetEntry) -> str:
    """Build a sensor legend prefix without repeating the block name."""
    return label_without_block(
        entry.label or entry.current_title or entry.device_name,
        entry.block,
        preserve_unassigned=True,
    )


def widget_id_for_block(block: str) -> str:
    """Return a deterministic widget ID for one vineyard block."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"ihv-soil-sensors-by-block-{block}"))


def widget_key_names(widget: dict[str, Any]) -> set[str]:
    """Collect all data-key names referenced by one widget."""
    config = widget.get("config")
    if not isinstance(config, dict):
        raise ValueError("Widget is missing config")
    datasources = config.get("datasources")
    if not isinstance(datasources, list):
        raise ValueError("Widget datasources are missing")

    key_names: set[str] = set()
    for datasource in datasources:
        if not isinstance(datasource, dict):
            continue
        data_keys = datasource.get("dataKeys")
        if not isinstance(data_keys, list):
            continue
        for data_key in data_keys:
            if not isinstance(data_key, dict):
                continue
            name = data_key.get("name")
            if isinstance(name, str) and name:
                key_names.add(name)
    return key_names


def is_quad_entry(entry: WidgetEntry) -> bool:
    """Return whether an entry already represents a quad soil device."""
    label = entry.label or entry.current_title
    return (
        entry.device_name.startswith(QUAD_DEVICE_PREFIX)
        or (isinstance(label, str) and "Soil Sensor (Quad)" in label)
    )


def is_supported_soil_entry(entry: WidgetEntry) -> bool:
    """Return whether a template widget should contribute to the soil dashboard."""
    label = entry.label or entry.current_title
    key_names = widget_key_names(entry.widget)
    if "matric_potential" in key_names:
        return False
    if is_quad_entry(entry):
        return True
    if entry.device_name.startswith(SOIL_DEVICE_PREFIX):
        return True
    return isinstance(label, str) and label.startswith("Soil Sensor")


def base_soil_entry(entries: list[WidgetEntry]) -> WidgetEntry:
    """Return one standard soil widget to clone for quad devices."""
    for entry in entries:
        if entry.device_name.startswith(SOIL_DEVICE_PREFIX):
            return entry
    raise ValueError("Template dashboard does not include a standard soil widget")


def build_quad_datasource(
    *,
    base_entry: WidgetEntry,
    device_id: str,
    quad_label: str,
    block: str,
    timeseries_keys: set[str],
) -> dict[str, Any]:
    """Clone a standard soil datasource and retarget it to one quad device."""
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
    template_entries: list[WidgetEntry],
    telemetry_inventory: dict[str, Any],
    mapping: dict[str, Any],
) -> list[WidgetEntry]:
    """Add quad soil devices missing from the live template widget set."""
    by_device_name = mapping.get("by_device_name")
    if not isinstance(by_device_name, dict):
        raise ValueError("Device block map is missing by_device_name")

    devices_by_name = telemetry_devices_by_name(telemetry_inventory)
    present_quad_devices = {
        entry.device_name for entry in template_entries if is_quad_entry(entry)
    }
    base_entry = base_soil_entry(template_entries)

    results: list[WidgetEntry] = []
    for device_name, mapped in by_device_name.items():
        if device_name in present_quad_devices:
            continue
        if not isinstance(device_name, str) or not device_name.startswith(QUAD_DEVICE_PREFIX):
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

        raw_timeseries_keys = telemetry_device.get("timeseries_keys")
        if not isinstance(raw_timeseries_keys, list):
            continue
        timeseries_keys = {
            key for key in raw_timeseries_keys if isinstance(key, str) and key
        }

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
            WidgetEntry(
                widget_id=f"quad-{device_name}",
                widget=widget,
                device_name=device_name,
                block=block,
                label=label,
                current_title=label,
            )
        )
    return results


def merged_datasources(entries: list[WidgetEntry]) -> list[dict[str, Any]]:
    """Merge all source datasources for a block into one widget datasource list."""
    datasources: list[dict[str, Any]] = []
    for entry in entries:
        config = entry.widget.get("config")
        if not isinstance(config, dict):
            raise ValueError(f"Widget {entry.widget_id} is missing config")
        source_datasources = config.get("datasources")
        if not isinstance(source_datasources, list):
            raise ValueError(f"Widget {entry.widget_id} datasources are missing")
        prefix = legend_prefix(entry)
        for datasource in source_datasources:
            if not isinstance(datasource, dict):
                continue
            cloned = copy.deepcopy(datasource)
            cloned["name"] = prefix
            data_keys = cloned.get("dataKeys")
            if isinstance(data_keys, list):
                for data_key in data_keys:
                    if not isinstance(data_key, dict):
                        continue
                    label = data_key.get("label")
                    if not isinstance(label, str) or not label:
                        name = data_key.get("name")
                        label = name if isinstance(name, str) and name else "value"
                    data_key["label"] = f"{prefix}: {label}"
            datasources.append(cloned)
    return datasources
