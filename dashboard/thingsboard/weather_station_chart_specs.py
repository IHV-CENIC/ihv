"""Define immutable Weather Station telemetry-series and chart-axis specifications.

ThingsBoard stores ATMOS 41 and Apogee SU-221 UV telemetry in metric units. This module owns
the generated series catalog, imperial display conversions, and stable axis assignments
consumed by the widget composition owner. Mutable exported-widget transformation lives in
:mod:`dashboard.thingsboard.weather_station_chart_policy`.
"""

from __future__ import annotations

from dataclasses import dataclass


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


AIR_TEMPERATURE_SERIES_SPECS = (
    LineSeriesSpec(
        "airTemperature",
        "ATMOS 41 air temperature",
        "°F",
        1,
        "#ef5350",
        CELSIUS_TO_FAHRENHEIT_POST_FUNC,
    ),
)

BROADBAND_SOLAR_SERIES_SPECS = (
    LineSeriesSpec(
        "Solar",
        "ATMOS 41 solar radiation (broadband)",
        "W/m²",
        1,
        "#f9a825",
    ),
)

UV_A_SERIES_SPECS = (
    LineSeriesSpec(
        "data_uv_a_irradiance_w_m2",
        "Apogee SU-221 irradiance (UV-A)",
        "W/m²",
        3,
        "#7e57c2",
    ),
)

KSTS_TEMPERATURE_SERIES_SPECS = (
    LineSeriesSpec(
        "airTemperature",
        "KSTS air temperature (5.43 mi)",
        "°F",
        1,
        "#1e88e5",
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


__all__ = [
    "AxisSpec",
    "AIR_TEMPERATURE_SERIES_SPECS",
    "BROADBAND_SOLAR_SERIES_SPECS",
    "CELSIUS_TO_FAHRENHEIT_POST_FUNC",
    "KSTS_TEMPERATURE_SERIES_SPECS",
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
    "UV_A_SERIES_SPECS",
    "WIND_COMPONENT_SERIES_SPECS",
]
