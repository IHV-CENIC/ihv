"""Build the widgets and layout cells for the Growing Degree Days dashboard."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from dashboard.thingsboard.gdd_multi_year_widget import (
    dashboard_widget as multi_year_dashboard_widget,
)
from dashboard.thingsboard.gdd_year_selector_widget import dashboard_widget
from dashboard.thingsboard.hybrid_gdd_backfill import (
    CUMULATIVE_GDD_KEY,
    DAILY_GDD_KEY,
    KSTS_CUMULATIVE_GDD_KEY,
    KSTS_DAILY_GDD_KEY,
)
from dashboard.thingsboard.thingsboard_dashboard_templates import required_mapping
from dashboard.thingsboard.thingsboard_datasource_helpers import (
    build_data_key,
    clone_layout_cell,
    clone_timeseries_widget_shell,
    retarget_datasource,
    stable_widget_id,
)
from dashboard.thingsboard.thingsboard_generated_dashboard_helpers import (
    ChartWidgetTemplateParts,
)


WEATHER_STATION_DEVICE_ID = "a4302a80-afca-11f0-b774-495d95d2e440"
NWS_REFERENCE_DEVICE_ID = "30ce38f0-8b72-11f1-8f07-39f8212df08f"
GDD_WIDGET_ID = stable_widget_id("growing-degree-days", "seasonal-gdd")
TEMPERATURE_WIDGET_ID = stable_widget_id("growing-degree-days", "daily-mean-temperature")
YEAR_SELECTOR_WIDGET_ID = stable_widget_id("growing-degree-days", "year-selector")
MULTI_YEAR_WIDGET_ID = stable_widget_id("growing-degree-days", "multi-year-comparison")
DAY_MS = 86_400_000
SEASON_YEAR = 2026
SEASON_START_MONTH = 1
SEASON_END_MONTH = 9
TIMEZONE = "America/Los_Angeles"

SEASON_MONTH_JAVASCRIPT = """var timestamp = Number(time);
if (!isFinite(timestamp)) {
  return null;
}
var monthParts = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/Los_Angeles",
  month: "numeric"
}).formatToParts(new Date(timestamp));
var month = null;
for (var index = 0; index < monthParts.length; index += 1) {
  if (monthParts[index].type === "month") {
    month = Number(monthParts[index].value);
    break;
  }
}
if (!isFinite(month) || month < 1 || month > 9) {
  return null;
}"""

ATMOS_AVAILABLE_YEAR_POST_FUNC = """var timestamp = Number(time);
if (!isFinite(timestamp)) {
  return null;
}
var yearParts = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/Los_Angeles",
  year: "numeric"
}).formatToParts(new Date(timestamp));
var year = null;
for (var index = 0; index < yearParts.length; index += 1) {
  if (yearParts[index].type === "year") {
    year = Number(yearParts[index].value);
    break;
  }
}
if (year !== 2026) {
  return null;
}
var numericValue = Number(value);
return isFinite(numericValue) ? numericValue : null;"""

SEASON_TEMPERATURE_POST_FUNC = (
    SEASON_MONTH_JAVASCRIPT
    + """
var temperatureC = Number(value);
return isFinite(temperatureC) ? temperatureC : null;"""
)


@dataclass(frozen=True)
class GddDashboardContent:
    """Widget and layout maps ready for generated-dashboard replacement.

    Attributes:
        widgets: Dashboard widget payloads keyed by their stable widget IDs.
        layouts: Matching main-layout cells keyed by the same widget IDs.
    """

    widgets: dict[str, Any]
    layouts: dict[str, Any]


def _post_processed_key(
    template: dict[str, Any],
    *,
    label: str,
    color: str,
    units: str,
    post_func_body: str,
    axis_id: str,
    chart_type: str,
) -> dict[str, Any]:
    """Build one post-processed daily temperature series.

    Args:
        template: ThingsBoard data-key payload to clone.
        label: Series label rendered in the chart.
        color: Series color.
        units: Unit label rendered for values.
        post_func_body: ThingsBoard JavaScript post-processing body.
        axis_id: Chart axis assigned to the series.
        chart_type: ThingsBoard chart type, such as ``"line"``.

    Returns:
        A cloned and configured ``airTemperature`` data key.

    Raises:
        ValueError: If the cloned data key has no object-shaped settings payload.
    """
    data_key = build_data_key(
        template,
        key_name="airTemperature",
        label=label,
        color=color,
        units=units,
        decimals=1,
    )
    data_key["usePostProcessing"] = True
    data_key["postFuncBody"] = post_func_body
    settings = required_mapping(
        data_key,
        "settings",
        "GDD data-key template has no settings",
    )
    settings["yAxisId"] = axis_id
    settings["type"] = chart_type
    return data_key


def _direct_gdd_key(
    template: dict[str, Any],
    *,
    key_name: str,
    label: str,
    color: str,
    axis_id: str,
    chart_type: str,
    post_func_body: str | None = None,
) -> dict[str, Any]:
    """Build one materialized GDD telemetry series.

    Args:
        template: ThingsBoard data-key payload to clone.
        key_name: Materialized telemetry key to read.
        label: Series label rendered in the chart.
        color: Series color.
        axis_id: Chart axis assigned to the series.
        chart_type: ThingsBoard chart type, such as ``"bar"`` or ``"line"``.
        post_func_body: Optional ThingsBoard JavaScript post-processing body.

    Returns:
        A cloned GDD data key configured for direct or post-processed reads.

    Raises:
        ValueError: If the cloned data key has no object-shaped settings payload.
    """
    data_key = build_data_key(
        template,
        key_name=key_name,
        label=label,
        color=color,
        units="°F-day",
        decimals=1,
    )
    data_key["usePostProcessing"] = post_func_body is not None
    if post_func_body is None:
        data_key.pop("postFuncBody", None)
    else:
        data_key["postFuncBody"] = post_func_body
    settings = required_mapping(
        data_key,
        "settings",
        "GDD data-key template has no settings",
    )
    settings["yAxisId"] = axis_id
    settings["type"] = chart_type
    return data_key


def _configure_gdd_axes(config: dict[str, Any]) -> None:
    """Give daily bars and cumulative curves independent readable scales.

    Args:
        config: Mutable ThingsBoard chart configuration.

    Returns:
        ``None``. The chart settings are updated in place.

    Raises:
        ValueError: If the chart has no object-shaped settings or default Y axis.
    """
    settings = required_mapping(
        config,
        "settings",
        "GDD chart template has no settings",
    )
    axes = required_mapping(
        settings,
        "yAxes",
        "GDD chart template has no Y axes",
    )
    default_axis = axes.get("default")
    if not isinstance(default_axis, dict):
        raise ValueError("GDD chart template has no default Y axis")
    settings["yAxes"] = {
        "dailyGdd": {
            **copy.deepcopy(default_axis),
            "id": "dailyGdd",
            "label": "Daily GDD",
            "position": "left",
            "units": "°F-day",
            "decimals": 1,
        },
        "seasonalGdd": {
            **copy.deepcopy(default_axis),
            "id": "seasonalGdd",
            "label": "Cumulative GDD",
            "position": "right",
            "units": "°F-day",
            "decimals": 1,
        },
    }
    legend = settings.get("legendConfig")
    if isinstance(legend, dict):
        legend.update(
            {
                "showMin": False,
                "showMax": True,
                "showAvg": False,
                "showTotal": False,
                "showLatest": True,
            }
        )


def _gdd_widget(template: ChartWidgetTemplateParts) -> dict[str, Any]:
    """Build daily bars plus corrected ATMOS and independent KSTS curves.

    Args:
        template: Chart widget, layout, datasource, and data-key template parts.

    Returns:
        A configured ThingsBoard timeseries widget.
    """
    parts = clone_timeseries_widget_shell(
        template.widget,
        widget_id=GDD_WIDGET_ID,
        widget_size=(24, 14),
        y_axis_label="Growing degree days",
        row=3,
        col=0,
    )
    parts.config["title"] = "Growing Degree Days — base 50 °F (Jan 1–Sep 30)"
    parts.config["useDashboardTimewindow"] = True
    corrected_atmos = _direct_gdd_key(
        template.datakey,
        key_name=CUMULATIVE_GDD_KEY,
        label="Corrected ATMOS cumulative GDD",
        color="#2e7d32",
        axis_id="seasonalGdd",
        chart_type="line",
        post_func_body=ATMOS_AVAILABLE_YEAR_POST_FUNC,
    )
    corrected_atmos_daily = _direct_gdd_key(
        template.datakey,
        key_name=DAILY_GDD_KEY,
        label="Corrected ATMOS daily GDD",
        color="#f9a825",
        axis_id="dailyGdd",
        chart_type="bar",
        post_func_body=ATMOS_AVAILABLE_YEAR_POST_FUNC,
    )
    ksts_cumulative = _direct_gdd_key(
        template.datakey,
        key_name=KSTS_CUMULATIVE_GDD_KEY,
        label="KSTS cumulative GDD",
        color="#1565c0",
        axis_id="seasonalGdd",
        chart_type="line",
    )
    ksts_daily = _direct_gdd_key(
        template.datakey,
        key_name=KSTS_DAILY_GDD_KEY,
        label="KSTS daily GDD",
        color="#90caf9",
        axis_id="dailyGdd",
        chart_type="bar",
    )
    parts.config["datasources"] = [
        retarget_datasource(
            template.datasource,
            name="ATMOS 41",
            device_id=WEATHER_STATION_DEVICE_ID,
            data_keys=[corrected_atmos, corrected_atmos_daily],
        ),
        retarget_datasource(
            template.datasource,
            name="NWS KSTS (5.43 mi)",
            device_id=NWS_REFERENCE_DEVICE_ID,
            data_keys=[ksts_cumulative, ksts_daily],
        ),
    ]
    _configure_gdd_axes(parts.config)
    return parts.widget


def _temperature_widget(template: ChartWidgetTemplateParts) -> dict[str, Any]:
    """Build the daily temperature input chart used to audit the GDD curve.

    Args:
        template: Chart widget, layout, datasource, and data-key template parts.

    Returns:
        A configured ThingsBoard timeseries widget.
    """
    parts = clone_timeseries_widget_shell(
        template.widget,
        widget_id=TEMPERATURE_WIDGET_ID,
        widget_size=(24, 10),
        y_axis_label="Daily mean air temperature",
        row=17,
        col=0,
    )
    parts.config["title"] = "Daily Mean Air Temperature (GDD input)"
    parts.config["useDashboardTimewindow"] = True
    temperature = _post_processed_key(
        template.datakey,
        label="Daily mean air temperature",
        color="#ef5350",
        units="°C",
        post_func_body=SEASON_TEMPERATURE_POST_FUNC,
        axis_id="default",
        chart_type="line",
    )
    nws_temperature = _post_processed_key(
        template.datakey,
        label="KSTS daily mean (5.43 mi)",
        color="#1565c0",
        units="°C",
        post_func_body=SEASON_TEMPERATURE_POST_FUNC,
        axis_id="default",
        chart_type="line",
    )
    parts.config["datasources"] = [
        retarget_datasource(
            template.datasource,
            name="ATMOS 41",
            device_id=WEATHER_STATION_DEVICE_ID,
            data_keys=[temperature],
        ),
        retarget_datasource(
            template.datasource,
            name="NWS KSTS (5.43 mi)",
            device_id=NWS_REFERENCE_DEVICE_ID,
            data_keys=[nws_temperature],
        ),
    ]
    return parts.widget


def _multi_year_widget(template: ChartWidgetTemplateParts) -> dict[str, Any]:
    """Build the fixed-window annual cumulative GDD overlay card.

    Args:
        template: Chart widget, layout, datasource, and data-key template parts.

    Returns:
        A configured tenant-owned multi-year comparison widget.
    """
    ksts_cumulative = _direct_gdd_key(
        template.datakey,
        key_name=KSTS_CUMULATIVE_GDD_KEY,
        label="KSTS cumulative GDD",
        color="#1565c0",
        axis_id="default",
        chart_type="line",
    )
    corrected_atmos = _direct_gdd_key(
        template.datakey,
        key_name=CUMULATIVE_GDD_KEY,
        label="Corrected ATMOS cumulative GDD",
        color="#2e7d32",
        axis_id="default",
        chart_type="line",
    )
    datasources = [
        retarget_datasource(
            template.datasource,
            name="NWS KSTS (5.43 mi)",
            device_id=NWS_REFERENCE_DEVICE_ID,
            data_keys=[ksts_cumulative],
        ),
        retarget_datasource(
            template.datasource,
            name="ATMOS 41",
            device_id=WEATHER_STATION_DEVICE_ID,
            data_keys=[corrected_atmos],
        ),
    ]
    return multi_year_dashboard_widget(
        widget_id=MULTI_YEAR_WIDGET_ID,
        datasources=datasources,
    )


def build_gdd_dashboard_content(
    template: ChartWidgetTemplateParts,
) -> GddDashboardContent:
    """Build the complete GDD widget and placement maps from one chart template.

    The returned maps share stable widget IDs and can be passed directly to
    ``replace_generated_dashboard_widgets``.

    Args:
        template: Chart widget, layout, datasource, and data-key template parts.

    Returns:
        The generated widgets and their matching main-layout cells.

    Raises:
        ValueError: If required widget, data-key, or axis settings are missing from the
            template.
    """
    widgets = {
        YEAR_SELECTOR_WIDGET_ID: dashboard_widget(widget_id=YEAR_SELECTOR_WIDGET_ID),
        TEMPERATURE_WIDGET_ID: _temperature_widget(template),
        GDD_WIDGET_ID: _gdd_widget(template),
        MULTI_YEAR_WIDGET_ID: _multi_year_widget(template),
    }
    layouts = {
        YEAR_SELECTOR_WIDGET_ID: {
            "sizeX": 24,
            "sizeY": 3,
            "mobileHeight": None,
            "row": 0,
            "col": 0,
        },
        GDD_WIDGET_ID: clone_layout_cell(
            template.layout,
            widget_size=(24, 14),
            row=3,
            col=0,
        ),
        TEMPERATURE_WIDGET_ID: clone_layout_cell(
            template.layout,
            widget_size=(24, 10),
            row=17,
            col=0,
        ),
        MULTI_YEAR_WIDGET_ID: clone_layout_cell(
            template.layout,
            widget_size=(24, 13),
            row=27,
            col=0,
        ),
    }
    return GddDashboardContent(widgets=widgets, layouts=layouts)


__all__ = [
    "ATMOS_AVAILABLE_YEAR_POST_FUNC",
    "DAY_MS",
    "GDD_WIDGET_ID",
    "GddDashboardContent",
    "MULTI_YEAR_WIDGET_ID",
    "NWS_REFERENCE_DEVICE_ID",
    "SEASON_END_MONTH",
    "SEASON_START_MONTH",
    "SEASON_TEMPERATURE_POST_FUNC",
    "SEASON_YEAR",
    "TEMPERATURE_WIDGET_ID",
    "TIMEZONE",
    "WEATHER_STATION_DEVICE_ID",
    "YEAR_SELECTOR_WIDGET_ID",
    "build_gdd_dashboard_content",
]
