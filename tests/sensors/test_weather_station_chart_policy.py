"""Exercise weather chart policy through complete widget construction."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

import sensors.dashboard.thingsboard.weather_station_chart_specs as specs
import sensors.dashboard.thingsboard.weather_station_dashboard_widgets as widgets
from common.io.json_helpers import load_json_object


@pytest.fixture
def chart_templates() -> tuple[dict[str, Any], dict[str, Any]]:
    """Load the line and wind templates with their tenant visual defaults."""
    payload = load_json_object(Path("sensors/dashboard/thingsboard/weather_station.json"))
    source = payload["configuration"]["widgets"]
    return source[widgets.WEATHER_WIDGET_ID], source[widgets.WIND_WIDGET_ID]


def test_complete_weather_widgets_copy_primary_source_and_series_defaults(
    chart_templates,
) -> None:
    """Keep input defaults while applying imperial and direct-read series contracts."""
    weather, wind = chart_templates
    weather["config"]["datasources"][0]["dataKeys"][0]["extra"] = {"keep": True}
    before = copy.deepcopy(chart_templates)
    result = widgets.build_weather_station_widgets(weather, wind)
    assert chart_templates == before
    temperature = result[widgets.WEATHER_WIDGET_ID]["config"]["datasources"][0]["dataKeys"][0]
    assert {key: temperature[key] for key in ("name", "label", "units", "decimals")} == {
        "name": "airTemperature",
        "label": "ATMOS 41 air temperature",
        "units": "°F",
        "decimals": 1,
    }
    assert temperature["usePostProcessing"] is True
    assert temperature["postFuncBody"] == specs.CELSIUS_TO_FAHRENHEIT_POST_FUNC
    solar = result[widgets.SOLAR_WIDGET_ID]["config"]["datasources"][0]["dataKeys"][0]
    assert {key: solar[key] for key in ("name", "label", "units", "decimals")} == {
        "name": "Solar",
        "label": "ATMOS 41 solar radiation (broadband)",
        "units": "W/m²",
        "decimals": 1,
    }
    assert solar["usePostProcessing"] is False
    assert "postFuncBody" not in solar
    temperature["extra"]["keep"] = False
    assert solar["extra"] == {"keep": True}
    assert chart_templates == before
    assert (
        result[widgets.WEATHER_WIDGET_ID]["config"]["datasources"][0]["deviceId"]
        == weather["config"]["datasources"][0]["deviceId"]
    )


def test_complete_weather_widgets_clone_axes_and_assign_rain_and_lightning(
    chart_templates,
) -> None:
    """Keep detached axis defaults and physical quantities on matching axes."""
    weather, wind = chart_templates
    weather["config"]["settings"]["yAxes"]["default"]["ticks"] = {"show": True}
    before = copy.deepcopy(chart_templates)
    result = widgets.build_weather_station_widgets(weather, wind)
    assert chart_templates == before
    lightning = result[widgets.RAIN_LIGHTNING_WIDGET_ID]["config"]
    assert [key["settings"]["yAxisId"] for key in lightning["datasources"][0]["dataKeys"]] == [
        "strikes",
        "distance",
    ]
    axes = lightning["settings"]["yAxes"]
    assert [
        (axis["id"], axis["label"], axis["position"], axis["units"], axis["decimals"])
        for axis in axes.values()
    ] == [
        ("strikes", "Strikes", "left", "count", 0),
        ("distance", "Distance", "right", "mi", 1),
    ]
    assert all(axis["ticks"] == {"show": True} for axis in axes.values())
    rainfall = result[widgets.RAINFALL_WIDGET_ID]["config"]
    interval, rolling24h, rolling10d = rainfall["datasources"][0]["dataKeys"]
    assert interval["settings"]["yAxisId"] == "rainfallInterval"
    assert [key["name"] for key in (rolling24h, rolling10d)] == [
        "rainfallRolling24h",
        "rainfallRolling10d",
    ]
    assert all(
        key["settings"]["yAxisId"] == "rainfallRolling" for key in (rolling24h, rolling10d)
    )
    assert all(
        key["postFuncBody"] == specs.MILLIMETERS_TO_INCHES_POST_FUNC
        for key in (rolling24h, rolling10d)
    )
    expected = {
        "showMin": False,
        "showMax": True,
        "showAvg": False,
        "showTotal": False,
        "showLatest": True,
    }
    assert {key: rainfall["settings"]["legendConfig"][key] for key in expected} == expected
    axes["strikes"]["ticks"]["show"] = False
    assert axes["distance"]["ticks"] == {"show": True}
    assert chart_templates == before


def test_complete_weather_widgets_preserve_wind_direction(chart_templates) -> None:
    """Convert speed while retaining the exported wind direction key unchanged."""
    weather, wind = chart_templates
    original = copy.deepcopy(wind["config"]["datasources"][0]["dataKeys"])
    result = widgets.build_weather_station_widgets(weather, wind)
    direction, speed = result[widgets.WIND_WIDGET_ID]["config"]["datasources"][0]["dataKeys"]
    assert direction == original[0]
    assert speed == {
        **original[1],
        "units": "mph",
        "decimals": 1,
        "usePostProcessing": True,
        "postFuncBody": specs.METERS_PER_SECOND_TO_MPH_POST_FUNC,
    }


@pytest.mark.parametrize(
    "section, value, message",
    [
        ("datasources", [], "Weather widget must have a direct-device datasource"),
        ("dataKeys", [], "Weather widget has no data-key template"),
        ("settings", None, "Rain widget has no object-shaped settings"),
        ("legendConfig", None, "Rain widget has no object-shaped legend configuration"),
        ("yAxes", {}, "Line widget has no default Y-axis template"),
    ],
)
def test_complete_weather_widgets_reject_malformed_export_templates(
    chart_templates, section, value, message
) -> None:
    """Reject malformed tenant templates through complete widget construction."""
    weather, wind = chart_templates
    if section == "dataKeys":
        weather["config"]["datasources"][0][section] = value
    elif section in {"legendConfig", "yAxes"}:
        weather["config"]["settings"][section] = value
    else:
        weather["config"][section] = value
    before = copy.deepcopy(chart_templates)
    with pytest.raises(ValueError, match=message):
        widgets.build_weather_station_widgets(weather, wind)
    assert chart_templates == before
