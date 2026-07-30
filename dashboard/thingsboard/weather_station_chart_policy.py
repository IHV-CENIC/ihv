"""Own Weather Station chart-series and imperial display policy.

This module defines the telemetry series rendered by the ATMOS 41 dashboard,
clones their ThingsBoard data keys, applies unit-conversion post-processing, and
configures chart axes, rainfall accumulation, and wind-speed display. Widget
titles, stable IDs, and payload composition live in
:mod:`dashboard.thingsboard.weather_station_dashboard_widgets`.
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any


CELSIUS_TO_FAHRENHEIT_POST_FUNC = """var celsius = Number(value);
return isFinite(celsius) ? (celsius * 9 / 5) + 32 : null;"""
METERS_PER_SECOND_TO_MPH_POST_FUNC = """var metersPerSecond = Number(value);
return isFinite(metersPerSecond) ? metersPerSecond * 2.2369362920544 : null;"""
KILOPASCALS_TO_INHG_POST_FUNC = """var kilopascals = Number(value);
return isFinite(kilopascals) ? kilopascals * 0.29529983071445 : null;"""
MILLIMETERS_TO_INCHES_POST_FUNC = """var millimeters = Number(value);
return isFinite(millimeters) ? millimeters / 25.4 : null;"""
KILOMETERS_TO_MILES_POST_FUNC = """var kilometers = Number(value);
return isFinite(kilometers) ? kilometers * 0.62137119223733 : null;"""

SELECTED_WINDOW_CUMULATIVE_POST_FUNC = """var intervalMillimeters = Number(value);
if (!isFinite(intervalMillimeters) || intervalMillimeters < 0) {
  return prevValue == null ? 0 : prevValue;
}
var intervalInches = intervalMillimeters / 25.4;
var previous = Number(prevValue);
return isFinite(previous) ? previous + intervalInches : intervalInches;"""


@dataclass(frozen=True)
class LineSeriesSpec:
    """Describe one generated Weather Station line-chart series.

    Attributes:
        name: ThingsBoard telemetry key name.
        label: Human-readable legend label.
        units: Display units after optional post-processing.
        decimals: Decimal precision used by ThingsBoard.
        color: Series color in CSS hexadecimal notation.
        post_func_body: Optional ThingsBoard JavaScript conversion function.
    """

    name: str
    label: str
    units: str
    decimals: int
    color: str
    post_func_body: str | None = None


@dataclass(frozen=True)
class AxisSpec:
    """Describe one generated Weather Station Y axis.

    Attributes:
        axis_id: Stable axis identifier referenced by data-key settings.
        label: Human-readable axis label.
        position: Chart side, normally ``"left"`` or ``"right"``.
        units: Display units shared by series assigned to the axis.
        decimals: Decimal precision used by ThingsBoard.
    """

    axis_id: str
    label: str
    position: str
    units: str
    decimals: int


WEATHER_SERIES_SPECS = (
    LineSeriesSpec("Solar", "Solar", "W/m²", 0, "#f9a825"),
    LineSeriesSpec(
        "airTemperature",
        "Air temperature",
        "°F",
        1,
        "#ef5350",
        CELSIUS_TO_FAHRENHEIT_POST_FUNC,
    ),
)

WIND_COMPONENT_SERIES_SPECS = (
    LineSeriesSpec(
        "windSpeed",
        "Wind speed",
        "mph",
        1,
        "#455a64",
        METERS_PER_SECOND_TO_MPH_POST_FUNC,
    ),
    LineSeriesSpec(
        "gustWindSpeed",
        "Wind gust",
        "mph",
        1,
        "#fb8c00",
        METERS_PER_SECOND_TO_MPH_POST_FUNC,
    ),
    LineSeriesSpec(
        "northWindSpeed",
        "North wind component",
        "mph",
        1,
        "#1e88e5",
        METERS_PER_SECOND_TO_MPH_POST_FUNC,
    ),
    LineSeriesSpec(
        "eastWindSpeed",
        "East wind component",
        "mph",
        1,
        "#00897b",
        METERS_PER_SECOND_TO_MPH_POST_FUNC,
    ),
)

PRESSURE_HUMIDITY_SERIES_SPECS = (
    LineSeriesSpec("relativeHumidity", "Relative humidity", "% RH", 1, "#43a047"),
    LineSeriesSpec(
        "humiditySensorTemperature",
        "Humidity sensor temperature",
        "°F",
        1,
        "#8e24aa",
        CELSIUS_TO_FAHRENHEIT_POST_FUNC,
    ),
    LineSeriesSpec(
        "vaporPressure",
        "Vapor pressure",
        "inHg",
        3,
        "#5e35b1",
        KILOPASCALS_TO_INHG_POST_FUNC,
    ),
    LineSeriesSpec(
        "atmosphericPressure",
        "Atmospheric pressure",
        "inHg",
        2,
        "#6d4c41",
        KILOPASCALS_TO_INHG_POST_FUNC,
    ),
)

RAINFALL_SERIES_SPECS = (
    LineSeriesSpec(
        "atmos41Precipitation",
        "Rainfall (interval)",
        "in",
        3,
        "#1e88e5",
        MILLIMETERS_TO_INCHES_POST_FUNC,
    ),
    LineSeriesSpec(
        "atmos41Precipitation",
        "Cumulative rainfall (selected window)",
        "in",
        3,
        "#1565c0",
        SELECTED_WINDOW_CUMULATIVE_POST_FUNC,
    ),
)

LIGHTNING_SERIES_SPECS = (
    LineSeriesSpec(
        "Strikes",
        "Lightning strikes (interval)",
        "count / interval",
        0,
        "#f4511e",
    ),
    LineSeriesSpec(
        "StrikeDistance",
        "Lightning distance",
        "mi",
        1,
        "#ffb300",
        KILOMETERS_TO_MILES_POST_FUNC,
    ),
)

ORIENTATION_SERIES_SPECS = (
    LineSeriesSpec("xOrientation", "X orientation", "°", 1, "#3949ab"),
    LineSeriesSpec("yOrientation", "Y orientation", "°", 1, "#00838f"),
)

RAINFALL_AXIS_SPECS = (
    AxisSpec("rainfallInterval", "Rainfall interval", "left", "in", 3),
    AxisSpec("rainfallCumulative", "Cumulative rainfall", "right", "in", 3),
)
LIGHTNING_AXIS_SPECS = (
    AxisSpec("strikes", "Strikes", "left", "count", 0),
    AxisSpec("distance", "Distance", "right", "mi", 1),
)
LIGHTNING_KEY_AXES = {
    "Strikes": "strikes",
    "StrikeDistance": "distance",
}


def data_key_template(widget: dict[str, Any]) -> dict[str, Any]:
    """Return the rich line-chart data-key schema from an exported weather widget.

    Args:
        widget: Exported ThingsBoard widget used as the chart template.

    Returns:
        The first data-key mapping from the widget's only datasource.

    Raises:
        ValueError: If the widget does not contain exactly one datasource with a data key.
    """
    datasources = widget.get("config", {}).get("datasources")
    if not isinstance(datasources, list) or len(datasources) != 1:
        raise ValueError("Weather widget must have exactly one direct-device datasource")
    keys = datasources[0].get("dataKeys")
    if not isinstance(keys, list) or not keys or not isinstance(keys[0], dict):
        raise ValueError("Weather widget has no data-key template")
    return keys[0]


def build_line_data_keys(
    template: dict[str, Any],
    specs: Sequence[LineSeriesSpec],
) -> list[dict[str, Any]]:
    """Build line-chart data keys while preserving tenant visual defaults.

    Args:
        template: Exported ThingsBoard data-key payload to clone.
        specs: Ordered series definitions to apply to cloned keys.

    Returns:
        Detached data-key payloads in the requested series order.
    """
    keys: list[dict[str, Any]] = []
    for spec in specs:
        key = copy.deepcopy(template)
        key.update(
            {
                "name": spec.name,
                "label": spec.label,
                "units": spec.units,
                "decimals": spec.decimals,
                "color": spec.color,
            }
        )
        key["usePostProcessing"] = spec.post_func_body is not None
        if spec.post_func_body is None:
            key.pop("postFuncBody", None)
        else:
            key["postFuncBody"] = spec.post_func_body
        keys.append(key)
    return keys


def configure_rainfall_legend(widget: dict[str, Any]) -> None:
    """Keep rainfall extrema and current values meaningful across both series.

    Args:
        widget: Mutable rainfall widget payload.

    Raises:
        ValueError: If the widget has no object-shaped settings or legend configuration.
    """
    settings = widget.get("config", {}).get("settings")
    if not isinstance(settings, dict):
        raise ValueError("Rain widget has no object-shaped settings")
    legend = settings.get("legendConfig")
    if not isinstance(legend, dict):
        raise ValueError("Rain widget has no object-shaped legend configuration")
    legend.update(
        {
            "showMin": False,
            "showMax": True,
            "showAvg": False,
            "showTotal": False,
            "showLatest": True,
        }
    )


def configure_y_axes(
    widget: dict[str, Any],
    axis_specs: Sequence[AxisSpec],
    key_axes: dict[str, str],
) -> None:
    """Assign plotted physical quantities to axes with matching display units.

    Args:
        widget: Mutable line-chart widget payload.
        axis_specs: Ordered chart-axis specifications.
        key_axes: Mapping from telemetry key names to configured axis IDs.

    Raises:
        ValueError: If the chart has no object-shaped settings or default Y-axis template.
    """
    settings = widget.get("config", {}).get("settings")
    if not isinstance(settings, dict):
        raise ValueError("Line widget has no object-shaped settings")
    y_axes = settings.get("yAxes")
    if not isinstance(y_axes, dict) or not isinstance(y_axes.get("default"), dict):
        raise ValueError("Line widget has no default Y-axis template")
    template = y_axes["default"]
    settings["yAxes"] = {
        spec.axis_id: {
            **copy.deepcopy(template),
            "id": spec.axis_id,
            "label": spec.label,
            "position": spec.position,
            "units": spec.units,
            "decimals": spec.decimals,
        }
        for spec in axis_specs
    }
    data_keys = widget["config"]["datasources"][0]["dataKeys"]
    for key in data_keys:
        name = key.get("name")
        if name in key_axes:
            key["settings"]["yAxisId"] = key_axes[name]


def configure_selected_window_cumulative_rainfall(
    rainfall: dict[str, Any],
) -> None:
    """Assign rainfall series to axes and enforce selected-window accumulation.

    Args:
        rainfall: Mutable rainfall widget with interval and cumulative data keys.

    Raises:
        ValueError: If the rainfall widget does not contain exactly two data keys.
    """
    data_keys = rainfall["config"]["datasources"][0]["dataKeys"]
    if len(data_keys) != 2:
        raise ValueError("Rainfall widget must contain exactly interval and cumulative keys")
    interval_key, cumulative_key = data_keys
    interval_key["settings"]["yAxisId"] = "rainfallInterval"
    cumulative_key["settings"]["yAxisId"] = "rainfallCumulative"
    cumulative_key["usePostProcessing"] = True
    cumulative_key["postFuncBody"] = SELECTED_WINDOW_CUMULATIVE_POST_FUNC


def configure_wind_speed_series(widget: dict[str, Any]) -> None:
    """Apply imperial units to the speed series in a ThingsBoard wind card.

    Args:
        widget: Mutable exported wind widget whose second data key is wind speed.
    """
    wind_speed_key = widget["config"]["datasources"][0]["dataKeys"][1]
    wind_speed_key.update(
        {
            "units": "mph",
            "decimals": 1,
            "usePostProcessing": True,
            "postFuncBody": METERS_PER_SECOND_TO_MPH_POST_FUNC,
        }
    )


__all__ = [
    "AxisSpec",
    "CELSIUS_TO_FAHRENHEIT_POST_FUNC",
    "KILOMETERS_TO_MILES_POST_FUNC",
    "KILOPASCALS_TO_INHG_POST_FUNC",
    "LIGHTNING_AXIS_SPECS",
    "LIGHTNING_KEY_AXES",
    "LIGHTNING_SERIES_SPECS",
    "LineSeriesSpec",
    "METERS_PER_SECOND_TO_MPH_POST_FUNC",
    "MILLIMETERS_TO_INCHES_POST_FUNC",
    "ORIENTATION_SERIES_SPECS",
    "PRESSURE_HUMIDITY_SERIES_SPECS",
    "RAINFALL_AXIS_SPECS",
    "RAINFALL_SERIES_SPECS",
    "SELECTED_WINDOW_CUMULATIVE_POST_FUNC",
    "WEATHER_SERIES_SPECS",
    "WIND_COMPONENT_SERIES_SPECS",
    "build_line_data_keys",
    "configure_rainfall_legend",
    "configure_selected_window_cumulative_rainfall",
    "configure_wind_speed_series",
    "configure_y_axes",
    "data_key_template",
]
