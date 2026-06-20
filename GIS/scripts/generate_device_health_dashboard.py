#!/usr/bin/env python3
"""Generate a ThingsBoard device health dashboard export from live template data."""

from __future__ import annotations

import argparse
import copy
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from GIS.scripts.direct_script_bootstrap import bootstrap_repo_root
except ModuleNotFoundError:  # Direct execution from GIS/scripts.
    from direct_script_bootstrap import bootstrap_repo_root

bootstrap_repo_root()

from dashboard.thingsboard.thingsboard_dashboard_generation_io import (  # noqa: E402
    load_dashboard_template_sources,
    write_dashboard_export,
)
from dashboard.thingsboard.thingsboard_dashboard_helpers import (  # noqa: E402
    telemetry_devices,
    telemetry_key_names,
)
from dashboard.thingsboard.thingsboard_generated_dashboard_helpers import (  # noqa: E402
    chart_widget_template_parts,
    configure_generated_dashboard,
    replace_generated_dashboard_widgets,
)
from dashboard.thingsboard.thingsboard_datasource_helpers import (  # noqa: E402
    build_data_key,
    clone_layout_cell,
    clone_timeseries_widget_shell,
    retarget_datasource,
    stable_widget_id,
)


@dataclass(frozen=True)
class MetricSpec:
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
class SelectedMetricDevice:
    """Device and telemetry key selected for one generated health metric widget.

    Attributes:
        device_id: ThingsBoard device ID used when retargeting the template datasource.
        device_name: Device name used for datasource names and telemetry labels.
        key_name: Telemetry key selected from the metric's candidate key list.
    """

    device_id: str
    device_name: str
    key_name: str


@dataclass(frozen=True)
class DeviceHealthWidgetRenderRequest:
    """Inputs needed to render one generated device-health metric widget.

    Attributes:
        template_widget: Template ThingsBoard widget payload to clone.
        template_datasource: Datasource template from the source chart widget.
        template_datakey: Data-key template from the source chart widget.
        spec: Metric title, telemetry key candidates, and display formatting.
        selected_devices: Device/key selections rendered as widget datasources.
        widget_id: Stable generated widget ID.
    """

    template_widget: dict[str, Any]
    template_datasource: dict[str, Any]
    template_datakey: dict[str, Any]
    spec: MetricSpec
    selected_devices: list[SelectedMetricDevice]
    widget_id: str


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


METRIC_SPECS = (
    MetricSpec(
        title="Battery Level",
        keys=("status_battery_level",),
        units="%",
        decimals=0,
    ),
    MetricSpec(
        title="Battery Telemetry",
        keys=("data_BAT", "data_battery"),
        units="%",
        decimals=0,
    ),
    MetricSpec(
        title="Battery Voltage",
        keys=("data_BatV",),
        units="V",
        decimals=2,
    ),
    MetricSpec(
        title="RSSI",
        keys=("rssi",),
        units="dBm",
        decimals=0,
    ),
    MetricSpec(
        title="SNR",
        keys=("snr",),
        units="dB",
        decimals=1,
    ),
    MetricSpec(
        title="Link Margin",
        keys=("status_margin",),
        units="dB",
        decimals=1,
    ),
    MetricSpec(
        title="Frame Counter",
        keys=("f_cnt",),
        units="",
        decimals=0,
    ),
    MetricSpec(
        title="Device Status",
        keys=("data_device_status",),
        units="",
        decimals=0,
    ),
)


def widget_id_for_metric(title: str) -> str:
    """Derive a stable widget UUID for one metric title."""
    return stable_widget_id("device-health", title)


def select_devices(
    devices: list[dict[str, Any]],
    candidate_keys: Sequence[str],
) -> list[SelectedMetricDevice]:
    """Select devices that expose at least one candidate telemetry key for a metric.

    Args:
        devices: Telemetry inventory device records from the shared ThingsBoard inventory
            helper.
        candidate_keys: Metric-specific telemetry keys ordered by preference.

    Returns:
        Devices with the first matching telemetry key selected, sorted by device name.
    """
    selected: list[SelectedMetricDevice] = []
    for device in sorted(devices, key=lambda item: str(item.get("name", ""))):
        key_set = telemetry_key_names(device)
        if key_set is None:
            continue
        for key_name in candidate_keys:
            if key_name in key_set:
                selected.append(
                    SelectedMetricDevice(
                        device_id=str(device.get("id", "")),
                        device_name=str(device.get("name", "unknown-device")),
                        key_name=key_name,
                    )
                )
                break
    return selected


def configure_widget(request: DeviceHealthWidgetRenderRequest) -> dict[str, Any]:
    """Clone and populate one metric widget using the selected device telemetry keys.

    Args:
        request: Template payloads, metric metadata, device selections, and widget ID
            for the generated metric widget.

    Returns:
        A generated ThingsBoard timeseries widget configured for one health metric.
    """
    widget_parts = clone_timeseries_widget_shell(
        request.template_widget,
        widget_id=request.widget_id,
        widget_size=(12, 6),
        y_axis_label=request.spec.units,
        row=0,
        col=0,
    )
    widget = widget_parts.widget
    config = widget_parts.config
    config["title"] = request.spec.title
    config["titleIcon"] = "monitor_heart"
    config["showTitle"] = True

    datasources: list[dict[str, Any]] = []
    for index, selected_device in enumerate(request.selected_devices):
        color = COLOR_PALETTE[index % len(COLOR_PALETTE)]
        datasources.append(
            retarget_datasource(
                request.template_datasource,
                name=selected_device.device_name,
                device_id=selected_device.device_id,
                data_keys=[
                    build_data_key(
                        request.template_datakey,
                        key_name=selected_device.key_name,
                        label=selected_device.device_name,
                        color=color,
                        units=request.spec.units,
                        decimals=request.spec.decimals,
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
    """Generate a full device-health dashboard export from a template and inventory."""
    configuration = template.get("configuration")
    if not isinstance(configuration, dict):
        raise ValueError("Template dashboard configuration is missing")
    devices = telemetry_devices(telemetry_inventory)

    template_parts = chart_widget_template_parts(configuration)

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
    layout_sections = configure_generated_dashboard(
        generated_configuration,
        state_name="Device Health",
        description=(
            "Fleet health dashboard for battery, uplink quality, and device status telemetry."
        ),
        error_prefix="Template dashboard",
        show_entities_select=False,
    )

    widget_map: dict[str, Any] = {}
    layout_map: dict[str, Any] = {}

    for index, spec in enumerate(METRIC_SPECS):
        selected_devices = select_devices(devices, spec.keys)
        if not selected_devices:
            continue
        current_widget_id = widget_id_for_metric(spec.title)
        widget_map[current_widget_id] = configure_widget(
            DeviceHealthWidgetRenderRequest(
                template_widget=template_parts.widget,
                template_datasource=template_parts.datasource,
                template_datakey=template_parts.datakey,
                spec=spec,
                selected_devices=selected_devices,
                widget_id=current_widget_id,
            )
        )
        layout_map[current_widget_id] = clone_layout_cell(
            template_parts.layout,
            widget_size=(12, 6),
            row=(index // 2) * 6,
            col=(index % 2) * 12,
        )

    replace_generated_dashboard_widgets(
        generated_configuration,
        layout_sections,
        widgets=widget_map,
        layout_widgets=layout_map,
    )
    return generated


def main() -> int:
    """Parse CLI arguments and write the generated device-health dashboard JSON."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--telemetry-inventory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    sources = load_dashboard_template_sources(
        template_path=args.template,
        telemetry_inventory_path=args.telemetry_inventory,
    )
    generated = generate_dashboard(sources.template, sources.telemetry_inventory)
    write_dashboard_export(args.output, generated)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
