"""Generate the public PurpleAir ThingsBoard dashboard from immutable chart specs.

The direct chart-specification owner supplies sensor and layout policy while this module
transforms a live chart template into the deterministic create payload.
"""

from __future__ import annotations

from typing import Any

from dashboard.purpleair import dashboard_chart_specs as _specs
from dashboard.thingsboard.thingsboard_datasource_payloads import (
    build_data_key,
    retarget_datasource,
)
from dashboard.thingsboard.thingsboard_dashboard_templates import (
    chart_widget_template_parts as _chart_widget_template_parts,
)
from dashboard.thingsboard.thingsboard_generated_dashboard_export import (
    prepare_generated_dashboard_export as _prepare_generated_dashboard_export,
    replace_generated_dashboard_widgets as _replace_generated_dashboard_widgets,
)
from dashboard.thingsboard.thingsboard_widget_shells import (
    clone_layout_cell,
    clone_timeseries_widget_shell,
    stable_widget_id,
)


def _configure_axis(config: dict[str, Any], spec: _specs.ChartSpec) -> None:
    """Give both supported line-chart axis schemas the same units and label.

    Args:
        config: Mutable ThingsBoard widget configuration.
        spec: Chart units, precision, and legend policy source.

    Raises:
        ValueError: If the chart has no object-shaped settings payload.
    """

    settings = config.get("settings")
    if not isinstance(settings, dict):
        raise ValueError("Dashboard line-chart template has no object-shaped settings")
    y_axis = settings.get("yAxis")
    if isinstance(y_axis, dict):
        y_axis["label"] = spec.units
    y_axes = settings.get("yAxes")
    if isinstance(y_axes, dict) and isinstance(y_axes.get("default"), dict):
        y_axes["default"].update(
            {"units": spec.units, "decimals": spec.decimals, "label": spec.units}
        )
    legend = settings.get("legendConfig")
    if isinstance(legend, dict):
        legend.update(
            {
                "direction": "row",
                "position": "bottom",
                "showMin": True,
                "showMax": True,
                "showAvg": True,
                "showLatest": True,
            }
        )


def _build_chart(
    chart_template: dict[str, Any],
    datasource_template: dict[str, Any],
    data_key_template: dict[str, Any],
    *,
    device_id: str,
    atmos41_device_id: str,
    spec: _specs.ChartSpec,
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """Build one device-bound chart plus its detached layout cell.

    Args:
        chart_template: Line-chart widget payload to clone.
        datasource_template: Direct-device datasource payload to clone.
        data_key_template: Telemetry data-key payload to clone.
        device_id: PurpleAir ThingsBoard device ID.
        atmos41_device_id: ATMOS 41 comparison device ID.
        spec: Chart series and deterministic grid placement.

    Returns:
        Stable widget ID, generated chart payload, and matching layout cell.
    """

    widget_id = stable_widget_id("purpleair", spec.slug)
    parts = clone_timeseries_widget_shell(
        chart_template,
        widget_id=widget_id,
        widget_size=(spec.size_x, spec.size_y),
        y_axis_label=spec.units,
        row=spec.row,
        col=spec.col,
    )
    parts.config["title"] = spec.title
    parts.config["useDashboardTimewindow"] = True
    parts.config["actions"] = {}
    datasources: list[dict[str, Any]] = []
    for source, name, current_device_id in (
        ("purpleair", "PurpleAir IHV", device_id),
        ("atmos41", "ATMOS 41", atmos41_device_id),
    ):
        source_series = [series for series in spec.series if series.source == source]
        if not source_series:
            continue
        data_keys: list[dict[str, Any]] = []
        for series in source_series:
            data_key = build_data_key(
                data_key_template,
                key_name=series.key,
                label=series.label,
                color=series.color,
                units=spec.units,
                decimals=spec.decimals,
            )
            data_key["usePostProcessing"] = series.post_func_body is not None
            if series.post_func_body is None:
                data_key.pop("postFuncBody", None)
            else:
                data_key["postFuncBody"] = series.post_func_body
            data_keys.append(data_key)
        datasources.append(
            retarget_datasource(
                datasource_template,
                name=name,
                device_id=current_device_id,
                data_keys=data_keys,
            )
        )
    parts.config["datasources"] = datasources
    _configure_axis(parts.config, spec)
    layout = clone_layout_cell(
        {"mobileHeight": None},
        widget_size=(spec.size_x, spec.size_y),
        row=spec.row,
        col=spec.col,
    )
    return widget_id, parts.widget, layout


def build_public_dashboard(
    source: dict[str, Any],
    *,
    device_id: str,
    atmos41_device_id: str,
) -> dict[str, Any]:
    """Build the deterministic public PurpleAir dashboard create payload.

    Args:
        source: ThingsBoard export containing a ``system.line_chart`` template.
        device_id: PurpleAir ThingsBoard device ID.
        atmos41_device_id: ATMOS 41 comparison device ID.

    Returns:
        A detached create payload with seven stable chart widgets and no
        server-assigned dashboard fields.

    Raises:
        ValueError: If either device ID is blank or required dashboard, chart,
            timewindow, settings, or layout sections are missing.
    """

    if not device_id.strip():
        raise ValueError("PurpleAir dashboard requires a non-empty device ID")
    if not atmos41_device_id.strip():
        raise ValueError("PurpleAir dashboard requires a non-empty ATMOS 41 device ID")
    prepared = _prepare_generated_dashboard_export(
        source,
        title=_specs.DASHBOARD_TITLE,
        description=_specs.DASHBOARD_DESCRIPTION,
        error_prefix="PurpleAir dashboard",
        show_entities_select=False,
    )
    template = _chart_widget_template_parts(
        prepared.configuration,
        type_full_fqn="system.line_chart",
    )
    widgets: dict[str, dict[str, Any]] = {}
    layouts: dict[str, dict[str, Any]] = {}
    for spec in _specs.CHART_SPECS:
        widget_id, widget, layout = _build_chart(
            template.widget,
            template.datasource,
            template.datakey,
            device_id=device_id,
            atmos41_device_id=atmos41_device_id,
            spec=spec,
        )
        widgets[widget_id] = widget
        layouts[widget_id] = layout

    configuration = prepared.configuration
    configuration["entityAliases"] = {}
    timewindow = configuration.get("timewindow")
    if not isinstance(timewindow, dict):
        raise ValueError("Dashboard template has no object-shaped global time window")
    timewindow["timezone"] = "America/Los_Angeles"
    aggregation = timewindow.get("aggregation")
    if not isinstance(aggregation, dict):
        raise ValueError("Dashboard template has no object-shaped aggregation")
    aggregation.update({"type": "AVG", "limit": 25000})

    settings = configuration.get("settings")
    if not isinstance(settings, dict):
        raise ValueError("Dashboard template has no object-shaped settings")
    settings.update(
        {
            "showTitle": True,
            "showDashboardsSelect": False,
            "showEntitiesSelect": False,
            "showDashboardTimewindow": True,
            "showDashboardExport": False,
            "toolbarAlwaysOpen": True,
        }
    )
    prepared.layout_sections.default_state["root"] = True
    _replace_generated_dashboard_widgets(
        configuration,
        prepared.layout_sections,
        widgets=widgets,
        layout_widgets=layouts,
    )
    return prepared.dashboard


__all__ = ["build_public_dashboard"]
