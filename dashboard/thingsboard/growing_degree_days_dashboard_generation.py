"""Generate the ATMOS 41 vineyard growing-degree-day dashboard."""

from __future__ import annotations

import argparse
import copy
import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from dashboard.thingsboard.thingsboard_dashboard_templates import required_mapping
from dashboard.thingsboard.thingsboard_datasource_helpers import (
    build_data_key,
    clone_layout_cell,
    clone_timeseries_widget_shell,
    retarget_datasource,
    stable_widget_id,
)
from dashboard.thingsboard.thingsboard_generated_dashboard_helpers import (
    chart_widget_template_parts,
    prepare_generated_dashboard_export,
    replace_generated_dashboard_widgets,
)
from dashboard.thingsboard.hybrid_gdd_backfill import (
    CUMULATIVE_GDD_KEY,
    DAILY_GDD_KEY,
    KSTS_CUMULATIVE_GDD_KEY,
    KSTS_DAILY_GDD_KEY,
)
from dashboard.thingsboard.gdd_year_selector_widget import dashboard_widget
from dashboard.thingsboard.gdd_multi_year_widget import (
    dashboard_widget as multi_year_dashboard_widget,
)


DASHBOARD_TITLE = "Growing Degree Days"
DASHBOARD_DESCRIPTION = (
    "Vineyard growing degree days for the selected January 1 through September 30 season. "
    "KSTS is available from 2020; corrected ATMOS appears only in years with vineyard sensor "
    "data. A separate multi-year card overlays every KSTS season and corrected ATMOS where "
    "available. Cumulative lines begin January 1. Corrected ATMOS uses the vineyard sensor "
    "whenever a daily mean exists and KSTS only for a missing day; source telemetry makes "
    "each substitution auditable. GDD uses mean air temperature, a 50 °F (10 °C) base, and "
    "no upper cap."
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

SERVER_ASSIGNED_TEMPLATE_FIELDS = {
    "assignedCustomers",
    "createdTime",
    "externalId",
    "id",
    "publicCustomerId",
    "tenantId",
    "version",
}


def _configure_timewindow(configuration: dict[str, Any]) -> None:
    """Fetch daily averages only for the visible January 1 through September 30 range."""

    timewindow = required_mapping(
        configuration,
        "timewindow",
        "GDD dashboard template has no timewindow",
    )
    timezone = ZoneInfo(TIMEZONE)
    visible_start = datetime(SEASON_YEAR, SEASON_START_MONTH, 1, tzinfo=timezone)
    visible_end = datetime(SEASON_YEAR, SEASON_END_MONTH + 1, 1, tzinfo=timezone)
    timewindow.update(
        {
            "hideAggregation": True,
            "hideAggInterval": True,
            "hideTimezone": False,
            "selectedTab": 1,
            "realtime": {
                "realtimeType": 0,
                "interval": DAY_MS,
                "timewindowMs": DAY_MS,
                "quickInterval": "CURRENT_DAY",
                "disableCustomInterval": True,
                "disableCustomGroupInterval": True,
                "hideInterval": True,
                "hideLastInterval": True,
                "hideQuickInterval": False,
            },
            "history": {
                "historyType": 1,
                "interval": DAY_MS,
                "timewindowMs": DAY_MS,
                "fixedTimewindow": {
                    "startTimeMs": int(visible_start.timestamp() * 1000),
                    "endTimeMs": int(visible_end.timestamp() * 1000) - 1,
                },
                "quickInterval": "CURRENT_DAY",
                "disableCustomInterval": True,
                "disableCustomGroupInterval": True,
                "hideInterval": True,
                "hideLastInterval": True,
                "hideFixedInterval": True,
                "hideQuickInterval": False,
            },
            "aggregation": {
                "type": "AVG",
                "interval": DAY_MS,
                "limit": 400,
            },
            "timezone": TIMEZONE,
        }
    )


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
    """Build one daily ATMOS temperature derivative for a chart."""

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
    """Build one direct materialized GDD telemetry key."""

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
    """Give daily bars and cumulative curves independent readable scales."""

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


def _gdd_widget(
    *,
    template_widget: dict[str, Any],
    template_datasource: dict[str, Any],
    template_key: dict[str, Any],
) -> dict[str, Any]:
    """Build daily bars plus corrected ATMOS and independent KSTS curves."""

    parts = clone_timeseries_widget_shell(
        template_widget,
        widget_id=GDD_WIDGET_ID,
        widget_size=(24, 14),
        y_axis_label="Growing degree days",
        row=3,
        col=0,
    )
    parts.config["title"] = "Growing Degree Days — base 50 °F (Jan 1–Sep 30)"
    parts.config["useDashboardTimewindow"] = True
    corrected_atmos = _direct_gdd_key(
        template_key,
        key_name=CUMULATIVE_GDD_KEY,
        label="Corrected ATMOS cumulative GDD",
        color="#2e7d32",
        axis_id="seasonalGdd",
        chart_type="line",
        post_func_body=ATMOS_AVAILABLE_YEAR_POST_FUNC,
    )
    corrected_atmos_daily = _direct_gdd_key(
        template_key,
        key_name=DAILY_GDD_KEY,
        label="Corrected ATMOS daily GDD",
        color="#f9a825",
        axis_id="dailyGdd",
        chart_type="bar",
        post_func_body=ATMOS_AVAILABLE_YEAR_POST_FUNC,
    )
    ksts_cumulative = _direct_gdd_key(
        template_key,
        key_name=KSTS_CUMULATIVE_GDD_KEY,
        label="KSTS cumulative GDD",
        color="#1565c0",
        axis_id="seasonalGdd",
        chart_type="line",
    )
    ksts_daily = _direct_gdd_key(
        template_key,
        key_name=KSTS_DAILY_GDD_KEY,
        label="KSTS daily GDD",
        color="#90caf9",
        axis_id="dailyGdd",
        chart_type="bar",
    )
    parts.config["datasources"] = [
        retarget_datasource(
            template_datasource,
            name="ATMOS 41",
            device_id=WEATHER_STATION_DEVICE_ID,
            data_keys=[corrected_atmos, corrected_atmos_daily],
        ),
        retarget_datasource(
            template_datasource,
            name="NWS KSTS (5.43 mi)",
            device_id=NWS_REFERENCE_DEVICE_ID,
            data_keys=[ksts_cumulative, ksts_daily],
        ),
    ]
    _configure_gdd_axes(parts.config)
    return parts.widget


def _temperature_widget(
    *,
    template_widget: dict[str, Any],
    template_datasource: dict[str, Any],
    template_key: dict[str, Any],
) -> dict[str, Any]:
    """Build the daily temperature input chart used to audit the GDD curve."""

    parts = clone_timeseries_widget_shell(
        template_widget,
        widget_id=TEMPERATURE_WIDGET_ID,
        widget_size=(24, 10),
        y_axis_label="Daily mean air temperature",
        row=17,
        col=0,
    )
    parts.config["title"] = "Daily Mean Air Temperature (GDD input)"
    parts.config["useDashboardTimewindow"] = True
    temperature = _post_processed_key(
        template_key,
        label="Daily mean air temperature",
        color="#ef5350",
        units="°C",
        post_func_body=SEASON_TEMPERATURE_POST_FUNC,
        axis_id="default",
        chart_type="line",
    )
    nws_temperature = _post_processed_key(
        template_key,
        label="KSTS daily mean (5.43 mi)",
        color="#1565c0",
        units="°C",
        post_func_body=SEASON_TEMPERATURE_POST_FUNC,
        axis_id="default",
        chart_type="line",
    )
    parts.config["datasources"] = [
        retarget_datasource(
            template_datasource,
            name="ATMOS 41",
            device_id=WEATHER_STATION_DEVICE_ID,
            data_keys=[temperature],
        ),
        retarget_datasource(
            template_datasource,
            name="NWS KSTS (5.43 mi)",
            device_id=NWS_REFERENCE_DEVICE_ID,
            data_keys=[nws_temperature],
        ),
    ]
    return parts.widget


def _multi_year_widget(
    *,
    template_datasource: dict[str, Any],
    template_key: dict[str, Any],
) -> dict[str, Any]:
    """Build the fixed-window annual cumulative GDD overlay card."""

    ksts_cumulative = _direct_gdd_key(
        template_key,
        key_name=KSTS_CUMULATIVE_GDD_KEY,
        label="KSTS cumulative GDD",
        color="#1565c0",
        axis_id="default",
        chart_type="line",
    )
    corrected_atmos = _direct_gdd_key(
        template_key,
        key_name=CUMULATIVE_GDD_KEY,
        label="Corrected ATMOS cumulative GDD",
        color="#2e7d32",
        axis_id="default",
        chart_type="line",
    )
    datasources = [
        retarget_datasource(
            template_datasource,
            name="NWS KSTS (5.43 mi)",
            device_id=NWS_REFERENCE_DEVICE_ID,
            data_keys=[ksts_cumulative],
        ),
        retarget_datasource(
            template_datasource,
            name="ATMOS 41",
            device_id=WEATHER_STATION_DEVICE_ID,
            data_keys=[corrected_atmos],
        ),
    ]
    return multi_year_dashboard_widget(
        widget_id=MULTI_YEAR_WIDGET_ID,
        datasources=datasources,
    )


def build_growing_degree_days_dashboard(source: dict[str, Any]) -> dict[str, Any]:
    """Build the tracked GDD dashboard from the live Weather Station chart schema."""

    prepared = prepare_generated_dashboard_export(
        source,
        title=DASHBOARD_TITLE,
        description=DASHBOARD_DESCRIPTION,
        error_prefix="GDD dashboard",
        show_entities_select=False,
    )
    template = chart_widget_template_parts(prepared.configuration)
    _configure_timewindow(prepared.configuration)
    settings = prepared.configuration.get("settings")
    if isinstance(settings, dict):
        settings["showDashboardTimewindow"] = False

    gdd_widget = _gdd_widget(
        template_widget=template.widget,
        template_datasource=template.datasource,
        template_key=template.datakey,
    )
    temperature_widget = _temperature_widget(
        template_widget=template.widget,
        template_datasource=template.datasource,
        template_key=template.datakey,
    )
    multi_year_widget = _multi_year_widget(
        template_datasource=template.datasource,
        template_key=template.datakey,
    )
    year_selector = dashboard_widget(widget_id=YEAR_SELECTOR_WIDGET_ID)
    widgets = {
        YEAR_SELECTOR_WIDGET_ID: year_selector,
        TEMPERATURE_WIDGET_ID: temperature_widget,
        GDD_WIDGET_ID: gdd_widget,
        MULTI_YEAR_WIDGET_ID: multi_year_widget,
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
    replace_generated_dashboard_widgets(
        prepared.configuration,
        prepared.layout_sections,
        widgets=widgets,
        layout_widgets=layouts,
    )
    for field in SERVER_ASSIGNED_TEMPLATE_FIELDS:
        prepared.dashboard.pop(field, None)
    return prepared.dashboard


def main() -> None:
    """Generate a GDD dashboard export from one Weather Station dashboard export."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = json.loads(args.source.read_text(encoding="utf-8"))
    if not isinstance(source, dict):
        raise ValueError("Dashboard source JSON must be an object")
    args.output.write_text(
        json.dumps(build_growing_degree_days_dashboard(source), indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
