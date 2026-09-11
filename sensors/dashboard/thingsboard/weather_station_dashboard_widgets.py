"""Compose ATMOS 41 widgets from live ThingsBoard chart templates.

Series and axis definitions live in
:mod:`sensors.dashboard.thingsboard.weather_station_chart_specs`. Exported-payload mutation
lives in :mod:`sensors.dashboard.thingsboard.weather_station_chart_policy`. Dashboard export
preparation, time-window policy, saved-layout preservation, and command-line output remain in
:mod:`sensors.dashboard.thingsboard.weather_station_dashboard_generation`.
"""

from __future__ import annotations

import copy
from typing import Any

from sensors.dashboard.thingsboard.weather_station_chart_policy import (
    build_line_data_keys as _build_line_data_keys,
    configure_rainfall_legend as _configure_rainfall_legend,
    configure_rolling_rainfall as _configure_rolling_rainfall,
    configure_wind_speed_series as _configure_wind_speed_series,
    configure_y_axes as _configure_y_axes,
    data_key_template as _data_key_template,
)
from sensors.dashboard.thingsboard.weather_station_chart_specs import (
    AIR_TEMPERATURE_SERIES_SPECS as _AIR_TEMPERATURE_SERIES_SPECS,
    BROADBAND_SOLAR_SERIES_SPECS as _BROADBAND_SOLAR_SERIES_SPECS,
    KSTS_TEMPERATURE_SERIES_SPECS as _KSTS_TEMPERATURE_SERIES_SPECS,
    LIGHTNING_AXIS_SPECS as _LIGHTNING_AXIS_SPECS,
    LIGHTNING_KEY_AXES as _LIGHTNING_KEY_AXES,
    LIGHTNING_SERIES_SPECS as _LIGHTNING_SERIES_SPECS,
    ORIENTATION_SERIES_SPECS as _ORIENTATION_SERIES_SPECS,
    PRESSURE_HUMIDITY_SERIES_SPECS as _PRESSURE_HUMIDITY_SERIES_SPECS,
    RAINFALL_AXIS_SPECS as _RAINFALL_AXIS_SPECS,
    RAINFALL_SERIES_SPECS as _RAINFALL_SERIES_SPECS,
    UV_A_SERIES_SPECS as _UV_A_SERIES_SPECS,
    WIND_COMPONENT_SERIES_SPECS as _WIND_COMPONENT_SERIES_SPECS,
)
from sensors.thingsboard.gdd_daily_contract import KSTS_DEVICE_ID as _KSTS_DEVICE_ID

WEATHER_WIDGET_ID = "7fae6ca0-1414-97b8-48d3-bb8d8bc0bb25"
WIND_WIDGET_ID = "0b96b4b5-acd1-6d25-6c86-26075912b416"
WIND_COMPONENTS_WIDGET_ID = "9245be80-96e0-4bcb-ae51-c01e7f87a4e9"
PRESSURE_HUMIDITY_WIDGET_ID = "2dceb863-7cec-4f85-8d7d-652c006f2341"
RAIN_LIGHTNING_WIDGET_ID = "1ad15a1c-6b95-4c7f-a016-4531b4d365ac"
ORIENTATION_WIDGET_ID = "9f438f8a-656a-48be-8274-16ff5c20ec57"
RAINFALL_WIDGET_ID = "d7f3a0d3-1e14-42dd-b32a-c96b6e2fa0ca"
SOLAR_WIDGET_ID = "bc80c57a-a733-4474-9f8d-2c18efbba20b"
APOGEE_UV_DEVICE_ID = "4fdaf9f0-5ad9-11f1-8f07-39f8212df08f"

_LINE_WIDGET_SPECS = {
    WEATHER_WIDGET_ID: (
        "Air Temperature",
        _AIR_TEMPERATURE_SERIES_SPECS,
    ),
    WIND_COMPONENTS_WIDGET_ID: (
        "Wind Components & Gust",
        _WIND_COMPONENT_SERIES_SPECS,
    ),
    PRESSURE_HUMIDITY_WIDGET_ID: (
        "Pressure & Humidity",
        _PRESSURE_HUMIDITY_SERIES_SPECS,
    ),
    RAINFALL_WIDGET_ID: (
        "Rainfall",
        _RAINFALL_SERIES_SPECS,
    ),
    RAIN_LIGHTNING_WIDGET_ID: (
        "Lightning",
        _LIGHTNING_SERIES_SPECS,
    ),
    ORIENTATION_WIDGET_ID: (
        "Station Orientation",
        _ORIENTATION_SERIES_SPECS,
    ),
    SOLAR_WIDGET_ID: (
        "Solar Radiation",
        _BROADBAND_SOLAR_SERIES_SPECS,
    ),
}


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
    primary_datasource = result["config"]["datasources"][0]
    result["config"]["datasources"] = [primary_datasource]
    primary_datasource["dataKeys"] = data_keys
    result["config"]["useDashboardTimewindow"] = True
    return result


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
            data_keys=_build_line_data_keys(data_key_template, series_specs),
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
    _configure_wind_speed_series(wind)
    return wind


def _append_device_datasource(
    widget: dict[str, Any],
    *,
    device_id: str,
    name: str,
    data_keys: list[dict[str, Any]],
) -> None:
    """Append one direct-device datasource cloned from the chart's ATMOS source.

    Args:
        widget: Mutable line-chart widget with exactly one ATMOS datasource.
        device_id: ThingsBoard identifier for the comparison device.
        name: Human-readable datasource name.
        data_keys: Fully configured telemetry keys for the comparison device.

    Raises:
        ValueError: If the chart does not have exactly one object-shaped datasource.
    """

    datasources = widget.get("config", {}).get("datasources")
    if (
        not isinstance(datasources, list)
        or len(datasources) != 1
        or not isinstance(datasources[0], dict)
    ):
        raise ValueError("Comparison chart must have exactly one direct-device datasource")
    datasource = copy.deepcopy(datasources[0])
    datasource["deviceId"] = device_id
    datasource["name"] = name
    datasource["dataKeys"] = data_keys
    datasources.append(datasource)


def build_weather_station_widgets(
    weather_template: dict[str, Any],
    wind_template: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Build the complete Weather Station widget map from two live export templates.

    The generic weather template supplies the visual chart and data-key schemas. The
    specialized wind template preserves ThingsBoard's direction-card behavior. ATMOS source
    bindings are cloned unchanged from those templates. The temperature chart adds the NWS
    KSTS reference device, and the solar chart adds the dedicated Apogee UV-A device.

    Args:
        weather_template: Exported line-chart widget used for conditions, component,
            pressure, rainfall, lightning, and orientation charts.
        wind_template: Exported wind widget used for the speed-and-direction card.

    Returns:
        Eight detached widgets keyed by their stable dashboard IDs.

    Raises:
        ValueError: If the weather template lacks the expected datasource, data-key, axis, or
            legend structures.
    """

    data_key_template = _data_key_template(weather_template)
    line_widgets = _build_standard_line_widgets(weather_template, data_key_template)

    rainfall = line_widgets[RAINFALL_WIDGET_ID]
    _configure_rainfall_legend(rainfall)
    _configure_y_axes(rainfall, _RAINFALL_AXIS_SPECS, {})
    _configure_rolling_rainfall(rainfall)

    lightning = line_widgets[RAIN_LIGHTNING_WIDGET_ID]
    _configure_y_axes(
        lightning,
        _LIGHTNING_AXIS_SPECS,
        _LIGHTNING_KEY_AXES,
    )

    weather = line_widgets[WEATHER_WIDGET_ID]
    _append_device_datasource(
        weather,
        device_id=_KSTS_DEVICE_ID,
        name="NWS KSTS (5.43 mi)",
        data_keys=_build_line_data_keys(
            data_key_template,
            _KSTS_TEMPERATURE_SERIES_SPECS,
        ),
    )

    solar = line_widgets[SOLAR_WIDGET_ID]
    _append_device_datasource(
        solar,
        device_id=APOGEE_UV_DEVICE_ID,
        name="Apogee SU-221 UV",
        data_keys=_build_line_data_keys(data_key_template, _UV_A_SERIES_SPECS),
    )

    return {
        WEATHER_WIDGET_ID: line_widgets[WEATHER_WIDGET_ID],
        WIND_WIDGET_ID: _build_wind_widget(wind_template),
        WIND_COMPONENTS_WIDGET_ID: line_widgets[WIND_COMPONENTS_WIDGET_ID],
        PRESSURE_HUMIDITY_WIDGET_ID: line_widgets[PRESSURE_HUMIDITY_WIDGET_ID],
        RAINFALL_WIDGET_ID: rainfall,
        RAIN_LIGHTNING_WIDGET_ID: lightning,
        ORIENTATION_WIDGET_ID: line_widgets[ORIENTATION_WIDGET_ID],
        SOLAR_WIDGET_ID: solar,
    }


__all__ = [
    "APOGEE_UV_DEVICE_ID",
    "ORIENTATION_WIDGET_ID",
    "PRESSURE_HUMIDITY_WIDGET_ID",
    "RAINFALL_WIDGET_ID",
    "RAIN_LIGHTNING_WIDGET_ID",
    "SOLAR_WIDGET_ID",
    "WEATHER_WIDGET_ID",
    "WIND_COMPONENTS_WIDGET_ID",
    "WIND_WIDGET_ID",
    "build_weather_station_widgets",
]
