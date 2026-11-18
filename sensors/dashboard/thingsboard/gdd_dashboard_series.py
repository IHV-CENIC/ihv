"""Own Growing Degree Days chart-series policy for generated dashboards.

This module builds the temperature and GDD telemetry keys used by the dashboard
widgets, binds cumulative curves to cloned datasources, supplies their
ThingsBoard post-processing scripts, and configures the
independent daily and cumulative axes. Widget payload and layout assembly live in
:mod:`sensors.dashboard.thingsboard.gdd_dashboard_widgets`.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from typing import Any

from sensors.thingsboard.gdd_daily_contract import (
    ATMOS_GDD_SEASON_YEARS,
    SEASON_END_MONTH,
    SEASON_START_MONTH,
    TIMEZONE_NAME,
)
from sensors.thingsboard.thingsboard_datasource_payloads import (
    build_data_key,
    configure_data_key_post_processing,
    retarget_datasource,
)
from common.io.json_helpers import required_json_container as _required_json_container
from sensors.dashboard.thingsboard.thingsboard_dashboard_templates import (
    ChartWidgetTemplateParts as _ChartWidgetTemplateParts,
)


_SEASON_MONTH_JAVASCRIPT = """var timestamp = Number(time);
if (!isFinite(timestamp)) {
  return null;
}
var monthParts = new Intl.DateTimeFormat("en-US", {
  timeZone: "__TIMEZONE_NAME__",
  month: "numeric"
}).formatToParts(new Date(timestamp));
var month = null;
for (var index = 0; index < monthParts.length; index += 1) {
  if (monthParts[index].type === "month") {
    month = Number(monthParts[index].value);
    break;
  }
}
if (!isFinite(month) || month < __SEASON_START_MONTH__ || month > __SEASON_END_MONTH__) {
  return null;
}"""
_SEASON_MONTH_JAVASCRIPT = (
    _SEASON_MONTH_JAVASCRIPT.replace("__TIMEZONE_NAME__", TIMEZONE_NAME)
    .replace("__SEASON_START_MONTH__", str(SEASON_START_MONTH))
    .replace("__SEASON_END_MONTH__", str(SEASON_END_MONTH))
)

ATMOS_AVAILABLE_YEAR_POST_FUNC = """var timestamp = Number(time);
if (!isFinite(timestamp)) {
  return null;
}
var yearParts = new Intl.DateTimeFormat("en-US", {
  timeZone: "__TIMEZONE_NAME__",
  year: "numeric"
}).formatToParts(new Date(timestamp));
var year = null;
for (var index = 0; index < yearParts.length; index += 1) {
  if (yearParts[index].type === "year") {
    year = Number(yearParts[index].value);
    break;
  }
}
if (__ATMOS_GDD_SEASON_YEARS__.indexOf(year) < 0) {
  return null;
}
var numericValue = Number(value);
return isFinite(numericValue) ? numericValue : null;""".replace(
    "__TIMEZONE_NAME__", TIMEZONE_NAME
).replace(
    "__ATMOS_GDD_SEASON_YEARS__",
    json.dumps(list(ATMOS_GDD_SEASON_YEARS), separators=(",", ":")),
)

SEASON_TEMPERATURE_POST_FUNC = (
    _SEASON_MONTH_JAVASCRIPT
    + """
var temperatureC = Number(value);
return isFinite(temperatureC) ? temperatureC : null;"""
)


def _build_chart_data_key(
    template: dict[str, Any],
    *,
    key_name: str,
    label: str,
    color: str,
    units: str,
    post_func_body: str | None,
    axis_id: str,
    chart_type: str,
) -> dict[str, Any]:
    """Build one cloned and configured GDD chart data key.

    Args:
        template: ThingsBoard data-key payload to clone.
        key_name: Telemetry key to read.
        label: Series label rendered in the chart.
        color: Series color.
        units: Unit label rendered for values.
        post_func_body: Optional ThingsBoard JavaScript post-processing body.
        axis_id: Chart axis assigned to the series.
        chart_type: ThingsBoard chart type, such as ``"bar"`` or ``"line"``.

    Returns:
        A cloned data key configured for the requested chart series.

    Raises:
        ValueError: If the cloned data key has no object-shaped settings payload.
    """
    data_key = build_data_key(
        template,
        key_name=key_name,
        label=label,
        color=color,
        units=units,
        decimals=1,
    )
    configure_data_key_post_processing(data_key, post_func_body)
    settings = _required_json_container(
        data_key.get("settings"),
        "settings",
        dict,
        error_message="GDD data-key template has no settings",
    )
    settings["yAxisId"] = axis_id
    settings["type"] = chart_type
    return data_key


def build_post_processed_temperature_key(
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
    return _build_chart_data_key(
        template,
        key_name="airTemperature",
        label=label,
        color=color,
        units=units,
        post_func_body=post_func_body,
        axis_id=axis_id,
        chart_type=chart_type,
    )


def build_gdd_data_key(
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
    return _build_chart_data_key(
        template,
        key_name=key_name,
        label=label,
        color=color,
        units="°F-day",
        post_func_body=post_func_body,
        axis_id=axis_id,
        chart_type=chart_type,
    )


@dataclass(frozen=True)
class CumulativeGddSeries:
    """Bind one cumulative curve's source and presentation to datasource construction.

    Attributes:
        name: Datasource name shown in the chart.
        device_id: ThingsBoard device carrying the materialized curve.
        key_name: Cumulative-GDD telemetry key to read.
        label: Curve label shown in the legend.
        color: Curve color.
        dashed: Distinguish air-derived curves with a dashed stroke.
    """

    name: str
    device_id: str
    key_name: str
    label: str
    color: str
    dashed: bool = False

    def datasource(self, template: _ChartWidgetTemplateParts) -> dict[str, Any]:
        """Clone one direct-device datasource and normalize its cumulative line.

        Args:
            template: Shared datasource and data-key template parts to clone.

        Returns:
            A detached datasource with one line on the default chart axis.

        Raises:
            ValueError: If the data key lacks object-shaped settings or line settings.
        """

        data_key = build_gdd_data_key(
            template.datakey,
            key_name=self.key_name,
            label=self.label,
            color=self.color,
            axis_id="default",
            chart_type="line",
        )
        settings = _required_json_container(
            data_key.get("settings"),
            "settings",
            dict,
            error_message="Block GDD line-chart template has no settings object",
        )
        line_settings = _required_json_container(
            settings.get("lineSettings"),
            "lineSettings",
            dict,
            error_message="Block GDD line-chart template has no lineSettings object",
        )
        line_settings["lineType"] = "dashed" if self.dashed else "solid"
        settings.pop("lineType", None)
        return retarget_datasource(
            template.datasource,
            name=self.name,
            device_id=self.device_id,
            data_keys=[data_key],
        )


def configure_gdd_axes(config: dict[str, Any]) -> None:
    """Give daily bars and cumulative curves independent readable scales.

    Args:
        config: Mutable ThingsBoard chart configuration.

    Raises:
        ValueError: If the chart has no object-shaped settings or default Y axis.
    """
    settings = _required_json_container(
        config.get("settings"),
        "settings",
        dict,
        error_message="GDD chart template has no settings",
    )
    axes = _required_json_container(
        settings.get("yAxes"),
        "yAxes",
        dict,
        error_message="GDD chart template has no Y axes",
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


__all__ = [
    "ATMOS_AVAILABLE_YEAR_POST_FUNC",
    "SEASON_TEMPERATURE_POST_FUNC",
    "CumulativeGddSeries",
    "build_gdd_data_key",
    "build_post_processed_temperature_key",
    "configure_gdd_axes",
]
