"""Discover and classify template entries for soil-by-block dashboards.

Template discovery, quad-device enrichment, datasource generation, and layout composition
exchange immutable :class:`WidgetEntry` records. This module owns that record, template
resolution, block ordering, and soil policy. Quad-device enrichment lives in
``thingsboard_soil_block_quad_entries``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sensors.dashboard.thingsboard.thingsboard_template_payloads import (
    first_datasource,
    widget_datasources,
)
from sensors.thingsboard.thingsboard_block_groups import (
    label_without_block,
    widget_group_for_block,
)
from sensors.thingsboard.thingsboard_telemetry_helpers import (
    telemetry_device_names_by_id,
)
from common.io.json_helpers import required_json_container as _required_json_container

SOIL_DEVICE_PREFIX = "SE01-LS-"
QUAD_DEVICE_PREFIX = "SE0X-LS-"


@dataclass(frozen=True)
class WidgetEntry:
    """Represent one soil widget and its resolved live device metadata.

    Attributes:
        widget_id: Source or generated widget identifier.
        widget: ThingsBoard widget payload.
        device_name: Resolved ThingsBoard device name.
        block: Canonical block or ``UNASSIGNED`` when no mapping exists.
        label: Optional mapped device label.
        current_title: Existing widget title, falling back to ``device_name``.
    """

    widget_id: str
    widget: dict[str, Any]
    device_name: str
    block: str
    label: str | None
    current_title: str


def widget_entries(
    template: dict[str, Any],
    telemetry_inventory: dict[str, Any],
    mapping: dict[str, Any],
) -> list[WidgetEntry]:
    """Resolve template widgets into device/block entry records.

    Args:
        template: Soil dashboard export containing widget configurations.
        telemetry_inventory: Live ThingsBoard device inventory.
        mapping: Device-to-block mapping with ``by_device_name`` entries.

    Returns:
        Template entries in dashboard iteration order.

    Raises:
        ValueError: If required dashboard, datasource, inventory, or mapping
            references are missing or invalid.
    """
    configuration = template.get("configuration")
    if not isinstance(configuration, dict):
        raise ValueError("Template dashboard configuration is missing")

    widgets = configuration.get("widgets")
    if not isinstance(widgets, dict) or not widgets:
        raise ValueError("Template dashboard has no widgets")

    by_device_name = mapping.get("by_device_name")
    if not isinstance(by_device_name, dict):
        raise ValueError("Device block map is missing by_device_name")

    names_by_id = telemetry_device_names_by_id(telemetry_inventory)
    entries: list[WidgetEntry] = []
    for widget_id, widget in widgets.items():
        if not isinstance(widget_id, str) or not isinstance(widget, dict):
            continue
        entries.append(
            _template_widget_entry(
                widget_id,
                widget,
                names_by_id=names_by_id,
                by_device_name=by_device_name,
            )
        )
    return entries


def _template_widget_entry(
    widget_id: str,
    widget: dict[str, Any],
    *,
    names_by_id: dict[str, str],
    by_device_name: dict[str, Any],
) -> WidgetEntry:
    """Resolve one validated template widget into the shared entry contract."""
    config = _required_json_container(
        widget.get("config"),
        "config",
        dict,
        error_message=f"Widget {widget_id} is missing config",
    )
    datasource = first_datasource(widget)
    device_id = datasource.get("deviceId")
    if not isinstance(device_id, str):
        raise ValueError(f"Widget {widget_id} datasource is missing deviceId")

    device_name = names_by_id.get(device_id)
    if not isinstance(device_name, str):
        raise ValueError(f"Widget {widget_id} references unknown deviceId {device_id}")

    block, label = _mapped_device_fields(device_name, by_device_name)
    title = config.get("title")
    return WidgetEntry(
        widget_id=widget_id,
        widget=widget,
        device_name=device_name,
        block=block,
        label=label,
        current_title=title if isinstance(title, str) and title else device_name,
    )


def _mapped_device_fields(
    device_name: str,
    by_device_name: dict[str, Any],
) -> tuple[str, str | None]:
    """Return the canonical block and optional label for one device name."""
    mapped = by_device_name.get(device_name)
    if not isinstance(mapped, dict):
        return "UNASSIGNED", None
    mapped_block = mapped.get("block")
    block = mapped_block if isinstance(mapped_block, str) and mapped_block else "UNASSIGNED"
    mapped_label = mapped.get("label")
    label = mapped_label if isinstance(mapped_label, str) and mapped_label else None
    return block, label


def ordered_blocks(mapping: dict[str, Any], entries: list[WidgetEntry]) -> list[str]:
    """Return represented blocks in device-map order, then stable fallback order.

    Args:
        mapping: Device/block mapping containing optional ``by_block`` order.
        entries: Resolved template and quad widget entries.

    Returns:
        Present blocks ordered by the mapping before unlisted blocks.
    """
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
    """Return unique rendered block groups in canonical order.

    Args:
        mapping: Device/block mapping used for block ordering.
        entries: Resolved template and quad widget entries.

    Returns:
        Group names in rendering order, without duplicate grouped blocks.
    """
    groups: list[str] = []
    for block in ordered_blocks(mapping, entries):
        group_name = widget_group_for_block(block)
        if group_name not in groups:
            groups.append(group_name)
    return groups


def legend_prefix(entry: WidgetEntry) -> str:
    """Build a sensor legend prefix without repeating the resolved block.

    Args:
        entry: Resolved template or quad widget entry.

    Returns:
        Label suitable for datasource and data-key legend prefixes.
    """
    return label_without_block(
        entry.label or entry.current_title or entry.device_name,
        entry.block,
        preserve_unassigned=True,
    )


def widget_key_names(widget: dict[str, Any]) -> set[str]:
    """Collect all data-key names referenced by one widget.

    Args:
        widget: ThingsBoard widget payload.

    Returns:
        Referenced telemetry key names.

    Raises:
        ValueError: If the widget lacks an object-shaped configuration or
            datasource list.
    """
    key_names: set[str] = set()
    for datasource in widget_datasources(widget):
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
    """Return whether an entry already represents a quad soil device.

    Args:
        entry: Resolved widget entry to classify.

    Returns:
        ``True`` for known quad device names or quad-labelled entries.
    """
    label = entry.label or entry.current_title
    return entry.device_name.startswith(QUAD_DEVICE_PREFIX) or (
        isinstance(label, str) and "Soil Sensor (Quad)" in label
    )


def is_supported_soil_entry(entry: WidgetEntry) -> bool:
    """Return whether a template widget should contribute to the soil dashboard.

    Args:
        entry: Resolved widget entry to classify.

    Returns:
        ``True`` for standard or quad soil sensors excluding matric-potential
        widgets.
    """
    label = entry.label or entry.current_title
    key_names = widget_key_names(entry.widget)
    if "matric_potential" in key_names:
        return False
    if is_quad_entry(entry):
        return True
    if entry.device_name.startswith(SOIL_DEVICE_PREFIX):
        return True
    return isinstance(label, str) and label.startswith("Soil Sensor")


__all__ = [
    "QUAD_DEVICE_PREFIX",
    "SOIL_DEVICE_PREFIX",
    "WidgetEntry",
    "is_quad_entry",
    "is_supported_soil_entry",
    "legend_prefix",
    "ordered_blocks",
    "ordered_widget_groups",
    "widget_entries",
    "widget_key_names",
]
