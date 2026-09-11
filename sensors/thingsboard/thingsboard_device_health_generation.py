"""Generate ThingsBoard device-health dashboard exports.

Metric selection and chart rendering remain local while the strict template and generated
export owners provide chart selection, normalization, metadata, and widget/layout replacement.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sensors.thingsboard.thingsboard_datasource_payloads import (
    build_data_key,
    retarget_datasource,
)
from sensors.thingsboard.thingsboard_device_health_metrics import (
    COLOR_PALETTE,
    METRIC_SPECS,
    MetricSpec,
    SelectedMetricDevice,
    select_devices,
    widget_id_for_metric,
)
from sensors.dashboard.thingsboard.thingsboard_dashboard_templates import (
    chart_widget_template_parts as _chart_widget_template_parts,
)
from sensors.dashboard.thingsboard.thingsboard_generated_dashboard_export import (
    prepare_generated_dashboard_export as _prepare_generated_dashboard_export,
    replace_generated_dashboard_widgets as _replace_generated_dashboard_widgets,
)
from sensors.thingsboard.thingsboard_telemetry_helpers import telemetry_devices
from sensors.dashboard.thingsboard.thingsboard_widget_shells import (
    clone_layout_cell,
    clone_timeseries_widget_shell,
)


DASHBOARD_TITLE = "Device Health"
DASHBOARD_DESCRIPTION = (
    "Fleet health dashboard for battery, uplink quality, and device status telemetry."
)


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
    devices = telemetry_devices(telemetry_inventory)
    prepared = _prepare_generated_dashboard_export(
        template,
        title=DASHBOARD_TITLE,
        description=DASHBOARD_DESCRIPTION,
        error_prefix="Device health dashboard",
        show_entities_select=False,
    )
    template_parts = _chart_widget_template_parts(prepared.configuration)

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

    _replace_generated_dashboard_widgets(
        prepared.configuration,
        prepared.layout_sections,
        widgets=widget_map,
        layout_widgets=layout_map,
    )
    return prepared.dashboard
