"""Shared helpers for grouped ThingsBoard metric dashboard generation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dashboard.thingsboard.thingsboard_dashboard_helpers import (
    telemetry_devices,
    telemetry_key_names,
)
from dashboard.thingsboard.thingsboard_datasource_helpers import (
    build_data_key,
    clone_timeseries_widget_shell,
    retarget_datasource,
    stable_widget_id,
)
from dashboard.thingsboard.thingsboard_grouped_layout_helpers import widget_title
from dashboard.thingsboard.thingsboard_soil_dashboard_helpers import (
    label_without_block,
    widget_group_for_block,
)

METRIC_ORDER = ("soil", "matric", "co2")
COLOR_PALETTE = ["#2196F3", "#4CAF50", "#FF9800", "#9C27B0"]
SOIL_METRIC_KEYS = ("data_water_SOIL1", "data_water_SOIL")


@dataclass(frozen=True)
class MetricKeySpec:
    """Telemetry-key metadata for a single-key generated dashboard metric.

    Attributes:
        metric: Internal metric family name.
        trigger_keys: Telemetry keys that classify a device into this metric family.
        key_name: Telemetry key to render in generated widget data keys.
        label: Data-key label to show in generated widgets.
        color: Chart series color to assign.
        units: Unit label to show for the rendered value.
        decimals: Decimal precision for rendered values.
    """

    metric: str
    trigger_keys: tuple[str, ...]
    key_name: str
    label: str
    color: str
    units: str
    decimals: int

    def data_key(self, template_datakey: dict[str, Any]) -> dict[str, Any]:
        """Build this metric's generated ThingsBoard data-key payload.

        Args:
            template_datakey: Data-key payload to clone.

        Returns:
            A generated ThingsBoard data-key payload for this metric.
        """
        return build_data_key(
            template_datakey,
            key_name=self.key_name,
            label=self.label,
            color=self.color,
            units=self.units,
            decimals=self.decimals,
        )


SINGLE_KEY_METRIC_SPECS = (
    MetricKeySpec(
        metric="co2",
        trigger_keys=("data_co2",),
        key_name="data_co2",
        label="CO2",
        color=COLOR_PALETTE[3],
        units="ppm",
        decimals=0,
    ),
    MetricKeySpec(
        metric="matric",
        trigger_keys=("matric_potential",),
        key_name="matric_potential",
        label="Matric Potential",
        color=COLOR_PALETTE[0],
        units="kPa",
        decimals=2,
    ),
)
SINGLE_KEY_METRIC_SPECS_BY_NAME = {
    metric_spec.metric: metric_spec for metric_spec in SINGLE_KEY_METRIC_SPECS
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


@dataclass(frozen=True)
class MetricWidgetRenderRequest:
    """Inputs required to render one grouped metric widget.

    Attributes:
        template_widget: Template widget payload to clone.
        template_datasource: Template datasource payload used for generated datasources.
        template_datakey: Template data-key payload used for generated metric keys.
        block: Rendered block or block-group name.
        slope: Optional slope label for slope-grouped dashboards.
        entries: Device entries included in the widget.
        widget_id: Deterministic widget ID to assign.
        widget_size: ``(sizeX, sizeY)`` dimensions for the generated widget.
        group_by_slope: Whether the title should include the slope label.
    """

    template_widget: dict[str, Any]
    template_datasource: dict[str, Any]
    template_datakey: dict[str, Any]
    block: str
    slope: str | None
    entries: list[DeviceEntry]
    widget_id: str
    widget_size: tuple[int, int]
    group_by_slope: bool


def metric_for_keys(key_names: set[str]) -> str | None:
    """Classify a live device into the primary metric family used by this dashboard."""
    for metric_spec in SINGLE_KEY_METRIC_SPECS:
        if any(key_name in key_names for key_name in metric_spec.trigger_keys):
            return metric_spec.metric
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
    """Resolve live telemetry devices to block/slope-aware dashboard entries."""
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


def widget_id_for_group(block: str, slope: str | None = None) -> str:
    """Return a deterministic widget id for one widget."""
    if slope is not None:
        return stable_widget_id(block, slope)
    return stable_widget_id(block)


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
    metric_spec = SINGLE_KEY_METRIC_SPECS_BY_NAME.get(metric)
    if metric_spec is None:
        raise ValueError(f"Unsupported metric {metric}")
    return [metric_spec.data_key(template_datakey)]


def entry_sort_key(entry: DeviceEntry) -> tuple[int, str, str]:
    """Return a stable display order for datasources inside one widget."""
    return (METRIC_ORDER.index(entry.metric), legend_prefix(entry), entry.device_name)


def configure_widget(request: MetricWidgetRenderRequest) -> dict[str, Any]:
    """Build one grouped widget.

    Args:
        request: Template payloads, group metadata, entries, and layout dimensions for
            the generated widget.

    Returns:
        A generated ThingsBoard widget payload for the requested metric group.
    """
    widget_parts = clone_timeseries_widget_shell(
        request.template_widget,
        widget_id=request.widget_id,
        widget_size=request.widget_size,
        y_axis_label="",
        row=0,
        col=0,
    )
    widget = widget_parts.widget
    config = widget_parts.config

    config["title"] = widget_title(
        request.block,
        request.slope,
        group_by_slope=request.group_by_slope,
    )

    config["datasources"] = [
        retarget_datasource(
            request.template_datasource,
            name=legend_prefix(entry),
            device_id=entry.device_id,
            data_keys=metric_data_keys(request.template_datakey, entry.metric, entry),
            prefix_data_key_labels=True,
        )
        for entry in sorted(request.entries, key=entry_sort_key)
    ]
    return widget
