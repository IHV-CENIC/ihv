"""Compose ATMOS 41 widgets from live ThingsBoard chart templates.

Series and axis definitions live in
:mod:`sensors.dashboard.thingsboard.weather_station.chart_specs`. Template validation,
cloning, and payload mutation stay private to this complete widget operation. Dashboard export
preparation, time-window policy, saved-layout preservation, and command-line output remain in
:mod:`sensors.dashboard.thingsboard.weather_station.dashboard_generation`.
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from typing import Any

from sensors.dashboard.thingsboard.weather_station.chart_specs import (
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
from sensors.thingsboard.gdd.daily_contract import KSTS_DEVICE_ID as _KSTS_DEVICE_ID
from sensors.thingsboard.thingsboard_datasource_payloads import (
    configure_data_key_post_processing,
)
from sensors.dashboard.thingsboard.weather_station.chart_specs import (
    AxisSpec as _AxisSpec,
    LineSeriesSpec as _LineSeriesSpec,
    METERS_PER_SECOND_TO_MPH_POST_FUNC as _METERS_PER_SECOND_TO_MPH_POST_FUNC,
)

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
    _configure_rainfall(rainfall)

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


def _data_key_template(widget: dict[str, Any]) -> dict[str, Any]:
    """Return the rich line-chart data-key schema from an exported weather widget.

    Args:
        widget: Exported ThingsBoard widget used as the chart template.

    Returns:
        The first data-key mapping from the widget's only datasource.

    Raises:
        ValueError: If the widget does not contain a first datasource with a data key.
    """
    datasources = widget.get("config", {}).get("datasources")
    if not isinstance(datasources, list) or not datasources:
        raise ValueError("Weather widget must have a direct-device datasource")
    keys = datasources[0].get("dataKeys")
    if not isinstance(keys, list) or not keys or not isinstance(keys[0], dict):
        raise ValueError("Weather widget has no data-key template")
    return keys[0]


def _build_line_data_keys(
    template: dict[str, Any],
    specs: Sequence[_LineSeriesSpec],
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
        configure_data_key_post_processing(key, spec.post_func_body)
        keys.append(key)
    return keys


def _configure_y_axes(
    widget: dict[str, Any],
    axis_specs: Sequence[_AxisSpec],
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


def _configure_rainfall(rainfall: dict[str, Any]) -> None:
    """Configure rainfall legends, axes, and rolling totals in admission order.

    Args:
        rainfall: Mutable generated rainfall widget with interval and rolling keys.

    Raises:
        ValueError: If legend, axes, or the ordered three-key rainfall contract is invalid.
    """

    settings = rainfall.get("config", {}).get("settings")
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
    _configure_y_axes(rainfall, _RAINFALL_AXIS_SPECS, {})
    data_keys = rainfall["config"]["datasources"][0]["dataKeys"]
    if len(data_keys) != 3:
        raise ValueError("Rainfall widget must contain interval, 24-hour, and 10-day keys")
    interval_key, rolling_24h_key, rolling_10d_key = data_keys
    if [key.get("name") for key in data_keys] != [
        "atmos41Precipitation",
        "rainfallRolling24h",
        "rainfallRolling10d",
    ]:
        raise ValueError(
            "Rainfall widget keys must be interval rain followed by the 24-hour and 10-day "
            "rolling totals"
        )
    interval_key["settings"]["yAxisId"] = "rainfallInterval"
    rolling_24h_key["settings"]["yAxisId"] = "rainfallRolling"
    rolling_10d_key["settings"]["yAxisId"] = "rainfallRolling"


def _configure_wind_speed_series(widget: dict[str, Any]) -> None:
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
            "postFuncBody": _METERS_PER_SECOND_TO_MPH_POST_FUNC,
        }
    )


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
