"""Generate the public PurpleAir ThingsBoard dashboard from a live chart template."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from dashboard.thingsboard.thingsboard_datasource_helpers import (
    build_data_key,
    clone_layout_cell,
    clone_timeseries_widget_shell,
    retarget_datasource,
    stable_widget_id,
)


DASHBOARD_TITLE = "PurpleAir — Iron Horse Vineyards"
DASHBOARD_DESCRIPTION = (
    "Public, read-only vineyard air-quality observations from PurpleAir sensor 286076. "
    "Particulate charts preserve the independent A and B laser-counter channels; "
    "environmental charts compare raw and simple-corrected PurpleAir readings with the "
    "nearby ATMOS 41 weather station."
)
ESTIMATED_TEMPERATURE_POST_FUNC = """var fahrenheit = Number(value);
return isFinite(fahrenheit) ? fahrenheit - 8 : null;"""
ESTIMATED_HUMIDITY_POST_FUNC = """var humidity = Number(value);
return isFinite(humidity) ? Math.min(100, humidity + 4) : null;"""
ATMOS41_TEMPERATURE_POST_FUNC = """var celsius = Number(value);
return isFinite(celsius) ? (celsius * 9 / 5) + 32 : null;"""


@dataclass(frozen=True)
class SeriesSpec:
    """One telemetry series rendered by a generated chart."""

    key: str
    label: str
    color: str
    source: str = "purpleair"
    post_func_body: str | None = None


@dataclass(frozen=True)
class ChartSpec:
    """One generated chart and its deterministic grid placement."""

    slug: str
    title: str
    units: str
    decimals: int
    size_x: int
    size_y: int
    row: int
    col: int
    series: tuple[SeriesSpec, ...]


_CHANNEL_A = "#7E57C2"
_CHANNEL_B = "#26A69A"
CHART_SPECS = (
    ChartSpec(
        "pm2-5",
        "PM2.5 — atmospheric estimate",
        "µg/m³",
        1,
        24,
        8,
        0,
        0,
        (
            SeriesSpec("pm2_5AtmA", "Channel A", _CHANNEL_A),
            SeriesSpec("pm2_5AtmB", "Channel B", _CHANNEL_B),
        ),
    ),
    ChartSpec(
        "pm1-0",
        "PM1.0 — atmospheric estimate",
        "µg/m³",
        1,
        12,
        8,
        8,
        0,
        (
            SeriesSpec("pm1_0AtmA", "Channel A", _CHANNEL_A),
            SeriesSpec("pm1_0AtmB", "Channel B", _CHANNEL_B),
        ),
    ),
    ChartSpec(
        "pm10-0",
        "PM10 — atmospheric estimate",
        "µg/m³",
        1,
        12,
        8,
        8,
        12,
        (
            SeriesSpec("pm10_0AtmA", "Channel A", _CHANNEL_A),
            SeriesSpec("pm10_0AtmB", "Channel B", _CHANNEL_B),
        ),
    ),
    ChartSpec(
        "temperature",
        "Temperature — PurpleAir vs ATMOS 41",
        "°F",
        1,
        12,
        8,
        16,
        0,
        (
            SeriesSpec("temperatureF", "PurpleAir operating", "#EF5350"),
            SeriesSpec(
                "temperatureF",
                "PurpleAir estimated ambient (−8°F)",
                "#FB8C00",
                post_func_body=ESTIMATED_TEMPERATURE_POST_FUNC,
            ),
            SeriesSpec(
                "airTemperature",
                "ATMOS 41 reference",
                "#43A047",
                source="atmos41",
                post_func_body=ATMOS41_TEMPERATURE_POST_FUNC,
            ),
        ),
    ),
    ChartSpec(
        "humidity",
        "Relative humidity — PurpleAir vs ATMOS 41",
        "% RH",
        1,
        12,
        8,
        16,
        12,
        (
            SeriesSpec("humidityPct", "PurpleAir operating", "#42A5F5"),
            SeriesSpec(
                "humidityPct",
                "PurpleAir estimated ambient (+4 points)",
                "#7E57C2",
                post_func_body=ESTIMATED_HUMIDITY_POST_FUNC,
            ),
            SeriesSpec(
                "relativeHumidity",
                "ATMOS 41 reference",
                "#43A047",
                source="atmos41",
            ),
        ),
    ),
    ChartSpec(
        "pressure",
        "Barometric pressure",
        "mbar",
        1,
        12,
        8,
        24,
        0,
        (SeriesSpec("pressureMb", "Pressure", "#8D6E63"),),
    ),
    ChartSpec(
        "confidence",
        "Sensor confidence",
        "%",
        0,
        12,
        8,
        24,
        12,
        (SeriesSpec("confidencePct", "Confidence", "#43A047"),),
    ),
)


def _template_parts(
    source: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Return validated chart, datasource, data-key, and layout templates."""

    configuration = source.get("configuration")
    if not isinstance(configuration, dict):
        raise ValueError("Dashboard template has no object-shaped configuration")
    widgets = configuration.get("widgets")
    if not isinstance(widgets, dict):
        raise ValueError("Dashboard template has no object-shaped widgets")
    for widget_id, candidate in widgets.items():
        if (
            not isinstance(candidate, dict)
            or candidate.get("typeFullFqn") != "system.line_chart"
        ):
            continue
        config = candidate.get("config")
        if not isinstance(config, dict):
            continue
        datasources = config.get("datasources")
        if not isinstance(datasources, list) or not datasources:
            continue
        datasource = datasources[0]
        if not isinstance(datasource, dict):
            continue
        data_keys = datasource.get("dataKeys")
        if (
            not isinstance(data_keys, list)
            or not data_keys
            or not isinstance(data_keys[0], dict)
        ):
            continue
        try:
            layouts = configuration["states"]["default"]["layouts"]["main"]["widgets"]
        except KeyError as error:
            raise ValueError("Dashboard template has no default main layout") from error
        layout = layouts.get(widget_id) if isinstance(layouts, dict) else None
        if not isinstance(layout, dict):
            raise ValueError("Dashboard template chart has no main-layout cell")
        return candidate, datasource, data_keys[0], layout
    raise ValueError("Dashboard template has no usable system.line_chart widget")


def _configure_axis(config: dict[str, Any], spec: ChartSpec) -> None:
    """Give both supported line-chart axis schemas the same units and label."""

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
    spec: ChartSpec,
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """Build one device-bound chart plus its detached layout cell."""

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
    """Build the deterministic public PurpleAir dashboard create payload."""

    if not device_id.strip():
        raise ValueError("PurpleAir dashboard requires a non-empty device ID")
    if not atmos41_device_id.strip():
        raise ValueError("PurpleAir dashboard requires a non-empty ATMOS 41 device ID")
    chart_template, datasource_template, data_key_template, _ = _template_parts(source)
    source_configuration = source.get("configuration")
    if not isinstance(source_configuration, dict):
        raise ValueError("Dashboard template has no object-shaped configuration")
    configuration = copy.deepcopy(source_configuration)
    widgets: dict[str, dict[str, Any]] = {}
    layouts: dict[str, dict[str, Any]] = {}
    for spec in CHART_SPECS:
        widget_id, widget, layout = _build_chart(
            chart_template,
            datasource_template,
            data_key_template,
            device_id=device_id,
            atmos41_device_id=atmos41_device_id,
            spec=spec,
        )
        widgets[widget_id] = widget
        layouts[widget_id] = layout

    configuration["description"] = DASHBOARD_DESCRIPTION
    configuration["widgets"] = widgets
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
    try:
        default_state = configuration["states"]["default"]
        main_layout = default_state["layouts"]["main"]
    except KeyError as error:
        raise ValueError("Dashboard template has no default main layout") from error
    if not isinstance(default_state, dict) or not isinstance(main_layout, dict):
        raise ValueError("Dashboard template default state is malformed")
    default_state.update({"name": DASHBOARD_TITLE, "root": True})
    main_layout["widgets"] = layouts

    return {
        "title": DASHBOARD_TITLE,
        "name": DASHBOARD_TITLE,
        "image": None,
        "mobileHide": False,
        "mobileOrder": None,
        "configuration": configuration,
        "resources": None,
    }


__all__ = [
    "CHART_SPECS",
    "DASHBOARD_DESCRIPTION",
    "DASHBOARD_TITLE",
    "ESTIMATED_HUMIDITY_POST_FUNC",
    "ESTIMATED_TEMPERATURE_POST_FUNC",
    "ChartSpec",
    "SeriesSpec",
    "build_public_dashboard",
]
