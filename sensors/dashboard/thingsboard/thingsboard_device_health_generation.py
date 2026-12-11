"""Own complete device-health dashboard generation.

Metric preferences, device selection, colors, private widget rendering, and
layout share this owner. Shared chart templates and export replacement retain
their independent ThingsBoard payload contracts.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sensors.inventory.sensor_inventory_policy import is_ignored_sensor_identity
from sensors.thingsboard.thingsboard_datasource_payloads import (
    build_data_key,
    retarget_datasource,
)
from sensors.dashboard.thingsboard.thingsboard_dashboard_templates import (
    ChartWidgetTemplateParts as _ChartWidgetTemplateParts,
    chart_widget_template_parts as _chart_widget_template_parts,
)
from sensors.dashboard.thingsboard.thingsboard_generated_dashboard_export import (
    prepare_generated_dashboard_export as _prepare_generated_dashboard_export,
    replace_generated_dashboard_widgets as _replace_generated_dashboard_widgets,
)
from sensors.thingsboard.thingsboard_telemetry_helpers import (
    telemetry_devices,
    telemetry_key_names,
)
from sensors.dashboard.thingsboard.thingsboard_widget_shells import (
    clone_layout_cell,
    clone_timeseries_widget_shell,
    stable_widget_id,
)


@dataclass(frozen=True)
class _MetricSpec:
    """Configuration for one generated device-health dashboard metric widget.

    Attributes:
        title: Widget title shown in the generated dashboard.
        keys: Telemetry keys to try in preference order for this metric.
        units: Unit label applied to generated data keys and the y-axis.
        decimals: Decimal precision applied to generated data keys.
    """

    title: str
    keys: tuple[str, ...]
    units: str
    decimals: int


@dataclass(frozen=True)
class _SelectedMetricDevice:
    """Device and telemetry key selected for one generated health metric widget.

    Attributes:
        device_id: ThingsBoard device ID used when retargeting the template datasource.
        device_name: Device name used for datasource names and telemetry labels.
        key_name: Telemetry key selected from the metric's candidate key list.
    """

    device_id: str
    device_name: str
    key_name: str


_COLOR_PALETTE = [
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


_METRIC_SPECS = (
    _MetricSpec(
        title="Battery Level",
        keys=("status_battery_level",),
        units="%",
        decimals=0,
    ),
    _MetricSpec(
        title="Battery Telemetry",
        keys=("data_BAT", "data_battery"),
        units="%",
        decimals=0,
    ),
    _MetricSpec(
        title="Battery Voltage",
        keys=("data_BatV",),
        units="V",
        decimals=2,
    ),
    _MetricSpec(
        title="RSSI",
        keys=("rssi",),
        units="dBm",
        decimals=0,
    ),
    _MetricSpec(
        title="SNR",
        keys=("snr",),
        units="dB",
        decimals=1,
    ),
    _MetricSpec(
        title="Link Margin",
        keys=("status_margin",),
        units="dB",
        decimals=1,
    ),
    _MetricSpec(
        title="Frame Counter",
        keys=("f_cnt",),
        units="",
        decimals=0,
    ),
    _MetricSpec(
        title="Device Status",
        keys=("data_device_status",),
        units="",
        decimals=0,
    ),
)


def _select_devices(
    devices: list[dict[str, Any]],
    candidate_keys: Sequence[str],
) -> list[_SelectedMetricDevice]:
    """Select devices that expose at least one candidate telemetry key for a metric.

    Args:
        devices: Telemetry inventory device records from the shared ThingsBoard inventory
            helper.
        candidate_keys: Metric-specific telemetry keys ordered by preference.

    Returns:
        Devices with the first matching telemetry key selected, sorted by device name.
    """
    selected: list[_SelectedMetricDevice] = []
    for device in sorted(devices, key=lambda item: str(item.get("name", ""))):
        key_set = telemetry_key_names(device)
        if key_set is None:
            continue
        for key_name in candidate_keys:
            if key_name in key_set:
                selected.append(
                    _SelectedMetricDevice(
                        device_id=str(device.get("id", "")),
                        device_name=str(device.get("name", "unknown-device")),
                        key_name=key_name,
                    )
                )
                break
    return selected


_DASHBOARD_TITLE = "Device Health"
_DASHBOARD_DESCRIPTION = (
    "Fleet health dashboard for battery, uplink quality, and device status telemetry."
)


def _configure_widget(
    template: _ChartWidgetTemplateParts,
    spec: _MetricSpec,
    selected_devices: list[_SelectedMetricDevice],
    widget_id: str,
) -> dict[str, Any]:
    """Clone and populate one metric widget using the selected device telemetry keys.

    Args:
        template: Chart template parts to clone.
        spec: Metric title, units, and data-key precision.
        selected_devices: Devices with the preferred available telemetry key.
        widget_id: Stable generated widget identifier.

    Returns:
        A generated ThingsBoard timeseries widget configured for one health metric.
    """
    widget_parts = clone_timeseries_widget_shell(
        template.widget,
        widget_id=widget_id,
        widget_size=(12, 6),
        y_axis_label=spec.units,
        row=0,
        col=0,
    )
    widget = widget_parts.widget
    config = widget_parts.config
    config["title"] = spec.title
    config["titleIcon"] = "monitor_heart"
    config["showTitle"] = True

    datasources: list[dict[str, Any]] = []
    for index, selected_device in enumerate(selected_devices):
        color = _COLOR_PALETTE[index % len(_COLOR_PALETTE)]
        datasources.append(
            retarget_datasource(
                template.datasource,
                name=selected_device.device_name,
                device_id=selected_device.device_id,
                data_keys=[
                    build_data_key(
                        template.datakey,
                        key_name=selected_device.key_name,
                        label=selected_device.device_name,
                        color=color,
                        units=spec.units,
                        decimals=spec.decimals,
                    )
                ],
            )
        )
    config["datasources"] = datasources
    return widget


def generate_dashboard(
    template: dict[str, Any],
    telemetry_inventory: dict[str, Any],
) -> dict[str, Any]:
    """Generate a full device-health dashboard export from a template and inventory.

    Args:
        template: Source ThingsBoard dashboard export containing a chart widget template.
        telemetry_inventory: ThingsBoard telemetry-key inventory export.

    Returns:
        Generated ThingsBoard dashboard export for fleet health review. Devices that the shared
        sensor-inventory policy excludes from IHV do not appear.

    Raises:
        ValueError: If the template configuration is missing or malformed.
    """
    devices = [
        device
        for device in telemetry_devices(telemetry_inventory)
        if not is_ignored_sensor_identity(device_name=device.get("name"))
    ]
    prepared = _prepare_generated_dashboard_export(
        template,
        title=_DASHBOARD_TITLE,
        description=_DASHBOARD_DESCRIPTION,
        error_prefix="Device health dashboard",
        show_entities_select=False,
    )
    template_parts = _chart_widget_template_parts(prepared.configuration)

    widget_map: dict[str, Any] = {}
    layout_map: dict[str, Any] = {}

    for index, spec in enumerate(_METRIC_SPECS):
        selected_devices = _select_devices(devices, spec.keys)
        if not selected_devices:
            continue
        current_widget_id = stable_widget_id("device-health", spec.title)
        widget_map[current_widget_id] = _configure_widget(
            template_parts,
            spec,
            selected_devices,
            current_widget_id,
        )
        layout_map[current_widget_id] = clone_layout_cell(
            template_parts.layout,
            widget_size=(12, 6),
            row=(index // 2) * 6,
            col=(index % 2) * 12,
        )

    _replace_generated_dashboard_widgets(
        prepared.configuration,
        prepared.layout_sections,
        widgets=widget_map,
        layout_widgets=layout_map,
    )
    return prepared.dashboard


__all__ = ["generate_dashboard"]
