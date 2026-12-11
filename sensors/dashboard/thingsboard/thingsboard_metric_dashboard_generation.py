"""Shared helpers for grouped ThingsBoard metric dashboard generation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sensors.thingsboard.thingsboard_datasource_payloads import (
    build_data_key,
    retarget_datasource,
)
from sensors.dashboard.thingsboard.thingsboard_grouped_layout import widget_title
from sensors.thingsboard.thingsboard_metric_entries import (
    DeviceEntry,
    entry_sort_key,
    legend_prefix,
)
from sensors.dashboard.thingsboard.thingsboard_widget_shells import (
    clone_timeseries_widget_shell,
    stable_widget_id,
)

COLOR_PALETTE = ["#2196F3", "#4CAF50", "#FF9800", "#9C27B0"]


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


def widget_id_for_group(block: str, slope: str | None = None) -> str:
    """Return a deterministic widget id for one widget."""
    if slope is not None:
        return stable_widget_id(block, slope)
    return stable_widget_id(block)


def soil_data_keys(
    template_datakey: dict[str, Any],
    entry: DeviceEntry,
) -> list[dict[str, Any]]:
    """Build soil-moisture datakeys for single-probe or lateral quad devices."""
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
                    label=f"Lateral position {index}",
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
