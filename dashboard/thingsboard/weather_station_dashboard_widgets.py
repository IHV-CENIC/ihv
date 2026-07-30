"""Build ATMOS 41 widget content from live ThingsBoard chart templates.

This module owns weather-series selection, display-unit conversion, chart axes, and widget
assembly. Dashboard export preparation, time-window policy, saved-layout preservation, and
command-line output remain in :mod:`weather_station_dashboard_generation`.
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from typing import Any


WEATHER_WIDGET_ID = "7fae6ca0-1414-97b8-48d3-bb8d8bc0bb25"
WIND_WIDGET_ID = "0b96b4b5-acd1-6d25-6c86-26075912b416"
WIND_COMPONENTS_WIDGET_ID = "9245be80-96e0-4bcb-ae51-c01e7f87a4e9"
PRESSURE_HUMIDITY_WIDGET_ID = "2dceb863-7cec-4f85-8d7d-652c006f2341"
RAIN_LIGHTNING_WIDGET_ID = "1ad15a1c-6b95-4c7f-a016-4531b4d365ac"
ORIENTATION_WIDGET_ID = "9f438f8a-656a-48be-8274-16ff5c20ec57"
RAINFALL_WIDGET_ID = "d7f3a0d3-1e14-42dd-b32a-c96b6e2fa0ca"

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

_LineSeriesSpec = tuple[str, str, str, int, str, str | None]
_AxisSpec = tuple[str, str, str, str, int]
_LineWidgetSpec = tuple[str, tuple[_LineSeriesSpec, ...]]

_LINE_WIDGET_SPECS: dict[str, _LineWidgetSpec] = {
    WEATHER_WIDGET_ID: (
        "Weather Conditions",
        (
            ("Solar", "Solar", "W/m²", 0, "#f9a825", None),
            (
                "airTemperature",
                "Air temperature",
                "°F",
                1,
                "#ef5350",
                CELSIUS_TO_FAHRENHEIT_POST_FUNC,
            ),
        ),
    ),
    WIND_COMPONENTS_WIDGET_ID: (
        "Wind Components & Gust",
        (
            (
                "windSpeed",
                "Wind speed",
                "mph",
                1,
                "#455a64",
                METERS_PER_SECOND_TO_MPH_POST_FUNC,
            ),
            (
                "gustWindSpeed",
                "Wind gust",
                "mph",
                1,
                "#fb8c00",
                METERS_PER_SECOND_TO_MPH_POST_FUNC,
            ),
            (
                "northWindSpeed",
                "North wind component",
                "mph",
                1,
                "#1e88e5",
                METERS_PER_SECOND_TO_MPH_POST_FUNC,
            ),
            (
                "eastWindSpeed",
                "East wind component",
                "mph",
                1,
                "#00897b",
                METERS_PER_SECOND_TO_MPH_POST_FUNC,
            ),
        ),
    ),
    PRESSURE_HUMIDITY_WIDGET_ID: (
        "Pressure & Humidity",
        (
            ("relativeHumidity", "Relative humidity", "% RH", 1, "#43a047", None),
            (
                "humiditySensorTemperature",
                "Humidity sensor temperature",
                "°F",
                1,
                "#8e24aa",
                CELSIUS_TO_FAHRENHEIT_POST_FUNC,
            ),
            (
                "vaporPressure",
                "Vapor pressure",
                "inHg",
                3,
                "#5e35b1",
                KILOPASCALS_TO_INHG_POST_FUNC,
            ),
            (
                "atmosphericPressure",
                "Atmospheric pressure",
                "inHg",
                2,
                "#6d4c41",
                KILOPASCALS_TO_INHG_POST_FUNC,
            ),
        ),
    ),
    RAINFALL_WIDGET_ID: (
        "Rainfall",
        (
            (
                "atmos41Precipitation",
                "Rainfall (interval)",
                "in",
                3,
                "#1e88e5",
                MILLIMETERS_TO_INCHES_POST_FUNC,
            ),
            (
                "atmos41Precipitation",
                "Cumulative rainfall (selected window)",
                "in",
                3,
                "#1565c0",
                SELECTED_WINDOW_CUMULATIVE_POST_FUNC,
            ),
        ),
    ),
    RAIN_LIGHTNING_WIDGET_ID: (
        "Lightning",
        (
            (
                "Strikes",
                "Lightning strikes (interval)",
                "count / interval",
                0,
                "#f4511e",
                None,
            ),
            (
                "StrikeDistance",
                "Lightning distance",
                "mi",
                1,
                "#ffb300",
                KILOMETERS_TO_MILES_POST_FUNC,
            ),
        ),
    ),
    ORIENTATION_WIDGET_ID: (
        "Station Orientation",
        (
            ("xOrientation", "X orientation", "°", 1, "#3949ab", None),
            ("yOrientation", "Y orientation", "°", 1, "#00838f", None),
        ),
    ),
}


def _data_key_template(widget: dict[str, Any]) -> dict[str, Any]:
    """Return the rich line-chart data-key schema from the exported weather widget.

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


def _line_data_keys(
    template: dict[str, Any],
    specs: Sequence[_LineSeriesSpec],
) -> list[dict[str, Any]]:
    """Build line-chart data keys while preserving the tenant's visual defaults.

    Args:
        template: Exported ThingsBoard data-key payload to clone.
        specs: Series name, label, units, decimals, color, and optional post-processing body.

    Returns:
        Cloned data-key payloads in the requested series order.
    """

    keys: list[dict[str, Any]] = []
    for name, label, units, decimals, color, post_func_body in specs:
        key = copy.deepcopy(template)
        key.update(
            {
                "name": name,
                "label": label,
                "units": units,
                "decimals": decimals,
                "color": color,
            }
        )
        key["usePostProcessing"] = post_func_body is not None
        if post_func_body is None:
            key.pop("postFuncBody", None)
        else:
            key["postFuncBody"] = post_func_body
        keys.append(key)
    return keys


def _configure_line_widget(
    widget: dict[str, Any],
    *,
    title: str,
    data_keys: list[dict[str, Any]],
) -> dict[str, Any]:
    """Clone a line widget and replace only its title and data contract.

    Args:
        widget: Exported ThingsBoard widget to clone.
        title: Chart title to display.
        data_keys: Fully configured datasource keys for the chart.

    Returns:
        A detached widget payload bound to the dashboard time window.
    """

    result = copy.deepcopy(widget)
    result["config"]["title"] = title
    result["config"]["datasources"][0]["dataKeys"] = data_keys
    result["config"]["useDashboardTimewindow"] = True
    return result


def _configure_rainfall_legend(widget: dict[str, Any]) -> None:
    """Keep rainfall extrema and current values meaningful across both series.

    Args:
        widget: Mutable rainfall widget payload.

    Returns:
        ``None``. The legend configuration is updated in place.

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


def _configure_y_axes(
    widget: dict[str, Any],
    axis_specs: Sequence[_AxisSpec],
    key_axes: dict[str, str],
) -> None:
    """Assign plotted physical quantities to axes with matching display units.

    Args:
        widget: Mutable line-chart widget payload.
        axis_specs: Axis ID, label, position, units, and decimal precision specifications.
        key_axes: Mapping from telemetry key names to configured axis IDs.

    Returns:
        ``None``. The chart axes and matching data-key settings are updated in place.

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
        axis_id: {
            **copy.deepcopy(template),
            "id": axis_id,
            "label": label,
            "position": position,
            "units": units,
            "decimals": decimals,
        }
        for axis_id, label, position, units, decimals in axis_specs
    }
    data_keys = widget["config"]["datasources"][0]["dataKeys"]
    for key in data_keys:
        name = key.get("name")
        if name in key_axes:
            key["settings"]["yAxisId"] = key_axes[name]


def _configure_selected_window_cumulative_rainfall(
    rainfall: dict[str, Any],
) -> None:
    """Configure the second clean-rainfall line as a selected-window cumulative value.

    Args:
        rainfall: Mutable rainfall widget with interval and cumulative data keys.

    Returns:
        ``None``. Both data keys are assigned to their axes and the cumulative key receives
        the selected-window post-processing body.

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


def _build_standard_line_widgets(
    weather_template: dict[str, Any],
    data_key_template: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Build every weather chart that shares the exported line-widget template.

    Args:
        weather_template: Exported line widget used for chart appearance and datasource
            binding.
        data_key_template: Exported data-key payload used for individual series.

    Returns:
        Configured line widgets keyed by their stable dashboard IDs.
    """

    return {
        widget_id: _configure_line_widget(
            weather_template,
            title=title,
            data_keys=_line_data_keys(data_key_template, series_specs),
        )
        for widget_id, (title, series_specs) in _LINE_WIDGET_SPECS.items()
    }


def _build_wind_widget(wind_template: dict[str, Any]) -> dict[str, Any]:
    """Convert the exported wind card to the dashboard's imperial display contract.

    Args:
        wind_template: Exported wind widget whose direction display and datasource remain
            authoritative.

    Returns:
        A detached wind widget bound to the dashboard time window with speed in miles per
        hour.
    """

    wind = copy.deepcopy(wind_template)
    wind["config"]["title"] = "Wind Speed & Direction"
    wind["config"]["useDashboardTimewindow"] = True
    wind_speed_key = wind["config"]["datasources"][0]["dataKeys"][1]
    wind_speed_key.update(
        {
            "units": "mph",
            "decimals": 1,
            "usePostProcessing": True,
            "postFuncBody": METERS_PER_SECOND_TO_MPH_POST_FUNC,
        }
    )
    return wind


def build_weather_station_widgets(
    weather_template: dict[str, Any],
    wind_template: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Build the complete Weather Station widget map from two live export templates.

    The generic weather template supplies the visual chart and data-key schemas. The
    specialized wind template preserves ThingsBoard's direction-card behavior. Source device
    bindings are cloned unchanged from those templates.

    Args:
        weather_template: Exported line-chart widget used for conditions, component,
            pressure, rainfall, lightning, and orientation charts.
        wind_template: Exported wind widget used for the speed-and-direction card.

    Returns:
        Seven detached widgets keyed by their stable dashboard IDs.

    Raises:
        ValueError: If the weather template lacks the expected datasource, data-key, axis, or
            legend structures.
    """

    data_key_template = _data_key_template(weather_template)
    line_widgets = _build_standard_line_widgets(weather_template, data_key_template)

    rainfall = line_widgets[RAINFALL_WIDGET_ID]
    _configure_rainfall_legend(rainfall)
    _configure_y_axes(
        rainfall,
        (
            ("rainfallInterval", "Rainfall interval", "left", "in", 3),
            ("rainfallCumulative", "Cumulative rainfall", "right", "in", 3),
        ),
        {},
    )
    _configure_selected_window_cumulative_rainfall(rainfall)

    lightning = line_widgets[RAIN_LIGHTNING_WIDGET_ID]
    _configure_y_axes(
        lightning,
        (
            ("strikes", "Strikes", "left", "count", 0),
            ("distance", "Distance", "right", "mi", 1),
        ),
        {"Strikes": "strikes", "StrikeDistance": "distance"},
    )

    return {
        WEATHER_WIDGET_ID: line_widgets[WEATHER_WIDGET_ID],
        WIND_WIDGET_ID: _build_wind_widget(wind_template),
        WIND_COMPONENTS_WIDGET_ID: line_widgets[WIND_COMPONENTS_WIDGET_ID],
        PRESSURE_HUMIDITY_WIDGET_ID: line_widgets[PRESSURE_HUMIDITY_WIDGET_ID],
        RAINFALL_WIDGET_ID: rainfall,
        RAIN_LIGHTNING_WIDGET_ID: lightning,
        ORIENTATION_WIDGET_ID: line_widgets[ORIENTATION_WIDGET_ID],
    }


__all__ = [
    "CELSIUS_TO_FAHRENHEIT_POST_FUNC",
    "KILOMETERS_TO_MILES_POST_FUNC",
    "KILOPASCALS_TO_INHG_POST_FUNC",
    "METERS_PER_SECOND_TO_MPH_POST_FUNC",
    "MILLIMETERS_TO_INCHES_POST_FUNC",
    "ORIENTATION_WIDGET_ID",
    "PRESSURE_HUMIDITY_WIDGET_ID",
    "RAINFALL_WIDGET_ID",
    "RAIN_LIGHTNING_WIDGET_ID",
    "SELECTED_WINDOW_CUMULATIVE_POST_FUNC",
    "WEATHER_WIDGET_ID",
    "WIND_COMPONENTS_WIDGET_ID",
    "WIND_WIDGET_ID",
    "build_weather_station_widgets",
]
