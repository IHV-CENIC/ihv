"""Generate the complete ATMOS 41 ThingsBoard dashboard from a live export."""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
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

DEFAULT_PLACEMENTS = {
    WEATHER_WIDGET_ID: (12, 12, 0, 0),
    WIND_WIDGET_ID: (6, 12, 0, 12),
    WIND_COMPONENTS_WIDGET_ID: (6, 12, 0, 18),
    PRESSURE_HUMIDITY_WIDGET_ID: (12, 12, 12, 0),
    RAINFALL_WIDGET_ID: (6, 12, 12, 12),
    RAIN_LIGHTNING_WIDGET_ID: (6, 6, 12, 18),
    ORIENTATION_WIDGET_ID: (6, 6, 18, 18),
}


def _widget(payload: dict[str, Any], widget_id: str) -> dict[str, Any]:
    """Return one known template widget or fail before producing a partial export."""

    configuration = payload.get("configuration")
    if not isinstance(configuration, dict) or not isinstance(
        configuration.get("widgets"), dict
    ):
        raise ValueError("Dashboard export has no object-shaped configuration.widgets")
    widget = configuration["widgets"].get(widget_id)
    if not isinstance(widget, dict):
        raise ValueError(f"Dashboard export has no weather widget {widget_id}")
    return widget


def _data_key_template(widget: dict[str, Any]) -> dict[str, Any]:
    """Return the rich line-chart key schema from the exported weather widget."""

    datasources = widget.get("config", {}).get("datasources")
    if not isinstance(datasources, list) or len(datasources) != 1:
        raise ValueError("Weather widget must have exactly one direct-device datasource")
    keys = datasources[0].get("dataKeys")
    if not isinstance(keys, list) or not keys or not isinstance(keys[0], dict):
        raise ValueError("Weather widget has no data-key template")
    return keys[0]


def _line_data_keys(
    template: dict[str, Any],
    specs: list[tuple[str, str, str, int, str, str | None]],
) -> list[dict[str, Any]]:
    """Build line-chart data keys while preserving the tenant's visual defaults."""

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
    """Clone a line widget and replace only its title and data contract."""

    result = copy.deepcopy(widget)
    result["config"]["title"] = title
    result["config"]["datasources"][0]["dataKeys"] = data_keys
    result["config"]["useDashboardTimewindow"] = True
    return result


def _configure_unaggregated_dashboard_timewindow(payload: dict[str, Any]) -> None:
    """Keep interval measurements intact in the default global time window."""

    configuration = payload.get("configuration")
    if not isinstance(configuration, dict):
        raise ValueError("Dashboard export has no object-shaped configuration")
    timewindow = configuration.get("timewindow")
    if not isinstance(timewindow, dict):
        raise ValueError("Dashboard export has no object-shaped global time window")
    aggregation = timewindow.get("aggregation")
    if not isinstance(aggregation, dict):
        raise ValueError("Dashboard global time window has no object-shaped aggregation")
    aggregation["type"] = "NONE"
    aggregation["limit"] = 25000


def _configure_rainfall_legend(widget: dict[str, Any]) -> None:
    """Keep per-series extrema and current values meaningful on two rainfall lines."""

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
    axis_specs: list[tuple[str, str, str, str, int]],
    key_axes: dict[str, str],
) -> None:
    """Give each plotted physical quantity an axis with matching units and precision."""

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
    """Make the second clean-rainfall line cumulative within the active time window."""

    data_keys = rainfall["config"]["datasources"][0]["dataKeys"]
    if len(data_keys) != 2:
        raise ValueError("Rainfall widget must contain exactly interval and cumulative keys")
    interval_key, cumulative_key = data_keys
    interval_key["settings"]["yAxisId"] = "rainfallInterval"
    cumulative_key["settings"]["yAxisId"] = "rainfallCumulative"
    cumulative_key["usePostProcessing"] = True
    cumulative_key["postFuncBody"] = SELECTED_WINDOW_CUMULATIVE_POST_FUNC


def _layout(size_x: int, size_y: int, row: int, col: int) -> dict[str, Any]:
    """Return one dashboard-grid layout cell."""

    return {"sizeX": size_x, "sizeY": size_y, "mobileHeight": None, "row": row, "col": col}


def _preserved_layouts(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Use saved dashboard coordinates; default only widgets absent from the source."""

    configuration = payload.get("configuration")
    if not isinstance(configuration, dict):
        raise ValueError("Dashboard export has no object-shaped configuration")
    try:
        source_layouts = configuration["states"]["default"]["layouts"]["main"]["widgets"]
    except KeyError as error:
        raise ValueError("Dashboard export has no default main widget layout") from error
    if not isinstance(source_layouts, dict):
        raise ValueError("Dashboard export main widget layout is not an object")
    return {
        widget_id: copy.deepcopy(source_layouts.get(widget_id))
        if isinstance(source_layouts.get(widget_id), dict)
        else _layout(*default)
        for widget_id, default in DEFAULT_PLACEMENTS.items()
    }


def _place_widget(
    widget: dict[str, Any],
    *,
    widget_id: str,
    layout: dict[str, Any],
) -> dict[str, Any]:
    """Give a widget its unique ThingsBoard identity and grid placement."""

    widget["id"] = widget_id
    widget.update(copy.deepcopy(layout))
    return widget


def build_weather_station_dashboard(source: dict[str, Any]) -> dict[str, Any]:
    """Build the full ATMOS 41 dashboard using the live export as visual template."""

    payload = copy.deepcopy(source)
    _configure_unaggregated_dashboard_timewindow(payload)
    weather_template = _widget(payload, WEATHER_WIDGET_ID)
    wind_template = _widget(payload, WIND_WIDGET_ID)
    data_key_template = _data_key_template(weather_template)

    weather = _configure_line_widget(
        weather_template,
        title="Weather Conditions",
        data_keys=_line_data_keys(
            data_key_template,
            [
                ("Solar", "Solar", "W/m²", 0, "#f9a825", None),
                (
                    "airTemperature",
                    "Air temperature",
                    "°F",
                    1,
                    "#ef5350",
                    CELSIUS_TO_FAHRENHEIT_POST_FUNC,
                ),
            ],
        ),
    )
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
    wind_components = _configure_line_widget(
        weather_template,
        title="Wind Components & Gust",
        data_keys=_line_data_keys(
            data_key_template,
            [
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
            ],
        ),
    )
    pressure_humidity = _configure_line_widget(
        weather_template,
        title="Pressure & Humidity",
        data_keys=_line_data_keys(
            data_key_template,
            [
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
            ],
        ),
    )
    rainfall = _configure_line_widget(
        weather_template,
        title="Rainfall",
        data_keys=_line_data_keys(
            data_key_template,
            [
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
            ],
        ),
    )
    _configure_rainfall_legend(rainfall)
    _configure_y_axes(
        rainfall,
        [
            ("rainfallInterval", "Rainfall interval", "left", "in", 3),
            ("rainfallCumulative", "Cumulative rainfall", "right", "in", 3),
        ],
        {},
    )
    _configure_selected_window_cumulative_rainfall(rainfall)
    rain_lightning = _configure_line_widget(
        weather_template,
        title="Lightning",
        data_keys=_line_data_keys(
            data_key_template,
            [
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
            ],
        ),
    )
    _configure_y_axes(
        rain_lightning,
        [
            ("strikes", "Strikes", "left", "count", 0),
            ("distance", "Distance", "right", "mi", 1),
        ],
        {"Strikes": "strikes", "StrikeDistance": "distance"},
    )
    orientation = _configure_line_widget(
        weather_template,
        title="Station Orientation",
        data_keys=_line_data_keys(
            data_key_template,
            [
                ("xOrientation", "X orientation", "°", 1, "#3949ab", None),
                ("yOrientation", "Y orientation", "°", 1, "#00838f", None),
            ],
        ),
    )

    widgets = {
        WEATHER_WIDGET_ID: weather,
        WIND_WIDGET_ID: wind,
        WIND_COMPONENTS_WIDGET_ID: wind_components,
        PRESSURE_HUMIDITY_WIDGET_ID: pressure_humidity,
        RAINFALL_WIDGET_ID: rainfall,
        RAIN_LIGHTNING_WIDGET_ID: rain_lightning,
        ORIENTATION_WIDGET_ID: orientation,
    }
    layouts = _preserved_layouts(payload)
    for widget_id, layout in layouts.items():
        _place_widget(
            widgets[widget_id],
            widget_id=widget_id,
            layout=layout,
        )

    configuration = payload["configuration"]
    configuration["widgets"] = widgets
    main_layout = configuration["states"]["default"]["layouts"]["main"]
    main_layout["widgets"] = copy.deepcopy(layouts)
    return payload


def main() -> None:
    """Generate a complete dashboard export from one stable weather-dashboard source."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = json.loads(args.source.read_text(encoding="utf-8"))
    if not isinstance(source, dict):
        raise ValueError("Dashboard source JSON must be an object")
    args.output.write_text(
        json.dumps(build_weather_station_dashboard(source), indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
