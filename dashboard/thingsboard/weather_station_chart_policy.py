"""Apply Weather Station chart policy to exported ThingsBoard widget payloads.

Immutable telemetry, conversion, and axis specifications live in
:mod:`dashboard.thingsboard.weather_station_chart_specs`. This module owns only
template validation, data-key cloning, and mutation of chart axes, rainfall
semantics, legends, and wind-speed display.
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from typing import Any

from dashboard.thingsboard.weather_station_chart_specs import (
    AxisSpec as _AxisSpec,
    LineSeriesSpec as _LineSeriesSpec,
    METERS_PER_SECOND_TO_MPH_POST_FUNC as _METERS_PER_SECOND_TO_MPH_POST_FUNC,
)


def data_key_template(widget: dict[str, Any]) -> dict[str, Any]:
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


def build_line_data_keys(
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


def configure_rolling_rainfall(
    rainfall: dict[str, Any],
) -> None:
    """Assign interval and server-calculated rolling rainfall to separate axes.

    Args:
        rainfall: Mutable rainfall widget with interval and both rolling data keys.

    Raises:
        ValueError: If the rainfall widget does not contain exactly three data keys.
    """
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
            "postFuncBody": _METERS_PER_SECOND_TO_MPH_POST_FUNC,
        }
    )


__all__ = [
    "build_line_data_keys",
    "configure_rainfall_legend",
    "configure_rolling_rainfall",
    "configure_wind_speed_series",
    "configure_y_axes",
    "data_key_template",
]
