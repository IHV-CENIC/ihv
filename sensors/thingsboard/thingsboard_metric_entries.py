"""Device selection and grouping helpers for generated metric dashboards."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sensors.dashboard.thingsboard.thingsboard_soil_dashboard_helpers import (
    label_without_block,
    widget_group_for_block,
)
from sensors.thingsboard.thingsboard_telemetry_helpers import (
    telemetry_devices,
    telemetry_key_names,
)

METRIC_ORDER = ("soil", "matric", "co2")
SOIL_METRIC_KEYS = ("data_water_SOIL1", "data_water_SOIL")
SINGLE_KEY_METRIC_TRIGGERS = {
    "co2": ("data_co2",),
    "matric": ("matric_potential",),
}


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
    for metric, trigger_keys in SINGLE_KEY_METRIC_TRIGGERS.items():
        if any(key_name in key_names for key_name in trigger_keys):
            return metric
    if any(key_name in key_names for key_name in SOIL_METRIC_KEYS):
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
    """Resolve live telemetry devices to block/slope-aware dashboard entries.

    Args:
        telemetry_inventory: ThingsBoard telemetry-key inventory export.
        mapping: Device block map containing ``by_device_name`` records.

    Returns:
        Device entries that have a supported metric, device ID, block, and slope.

    Raises:
        ValueError: If the device block map is missing ``by_device_name``.
    """
    by_device_name = mapping.get("by_device_name")
    if not isinstance(by_device_name, dict):
        raise ValueError("Device block map is missing by_device_name")

    entries: list[DeviceEntry] = []
    for device in telemetry_devices(telemetry_inventory):
        device_name = device.get("name")
        device_id = device.get("id")
        if not isinstance(device_name, str) or not isinstance(device_id, str):
            continue
        key_names = telemetry_key_names(device)
        if key_names is None:
            continue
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


def group_key_parts(group_key: Any, *, group_by_slope: bool) -> tuple[str, str | None]:
    """Return the block and optional slope encoded in one grouped metric key.

    Args:
        group_key: Render key returned by the grouped-layout helpers.
        group_by_slope: Whether the key should be a ``(block, slope)`` tuple.

    Returns:
        The block/group name and optional slope for widget generation.

    Raises:
        ValueError: If the key does not match the expected grouped-dashboard shape.
    """
    if group_by_slope:
        if not isinstance(group_key, tuple) or len(group_key) != 2:
            raise ValueError("Grouped slope dashboard key must be a block/slope tuple")
        block, slope = group_key
        if not isinstance(block, str) or not isinstance(slope, str):
            raise ValueError("Grouped slope dashboard key values must be strings")
        return block, slope
    if not isinstance(group_key, str):
        raise ValueError("Grouped block dashboard key must be a string")
    return group_key, None


def entry_sort_key(entry: DeviceEntry) -> tuple[int, str, str]:
    """Return a stable display order for datasources inside one widget."""
    return (METRIC_ORDER.index(entry.metric), legend_prefix(entry), entry.device_name)
