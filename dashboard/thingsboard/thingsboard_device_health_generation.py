"""Generate ThingsBoard device-health dashboard exports."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from dashboard.thingsboard.thingsboard_datasource_helpers import (
    build_data_key,
    clone_layout_cell,
    clone_timeseries_widget_shell,
    retarget_datasource,
)
from dashboard.thingsboard.thingsboard_device_health_metrics import (
    COLOR_PALETTE,
    METRIC_SPECS,
    MetricSpec,
    SelectedMetricDevice,
    select_devices,
    widget_id_for_metric,
)
from dashboard.thingsboard.thingsboard_generated_dashboard_helpers import (
    chart_widget_template_parts,
    configure_generated_dashboard,
    replace_generated_dashboard_widgets,
)
from dashboard.thingsboard.thingsboard_telemetry_helpers import telemetry_devices


@dataclass(frozen=True)
class DeviceHealthWidgetRenderRequest:
    """Inputs needed to render one generated device-health metric widget.

    Attributes:
        template_widget: Template ThingsBoard widget payload to clone.
        template_datasource: Datasource template from the source chart widget.
        template_datakey: Data-key template from the template datasource.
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
    """Generate a full device-health dashboard export from a template and inventory.

    Args:
        template: Source ThingsBoard dashboard export containing a chart widget template.
        telemetry_inventory: ThingsBoard telemetry-key inventory export.

    Returns:
        Generated ThingsBoard dashboard export for fleet health review.

    Raises:
        ValueError: If the template configuration is missing or malformed.
    """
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
