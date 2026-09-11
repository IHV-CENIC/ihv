"""Unit and ownership-boundary coverage for Weather Station chart policy."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

import sensors.dashboard.thingsboard.weather_station_chart_policy as policy
import sensors.dashboard.thingsboard.weather_station_chart_specs as specs
import sensors.dashboard.thingsboard.weather_station_dashboard_widgets as widgets


def _data_key_template() -> dict[str, object]:
    """Return a representative exported ThingsBoard data-key payload."""
    return {
        "name": "template",
        "label": "Template",
        "units": "metric",
        "decimals": 2,
        "color": "#000000",
        "usePostProcessing": True,
        "postFuncBody": "return value;",
        "settings": {
            "yAxisId": "default",
            "type": "line",
        },
    }


def test_build_line_data_keys_clones_and_applies_typed_series_specs() -> None:
    """Keep cloned visual defaults while replacing the telemetry data contract."""
    template = _data_key_template()
    original = copy.deepcopy(template)

    data_keys = policy.build_line_data_keys(
        template,
        specs.AIR_TEMPERATURE_SERIES_SPECS,
    )

    assert template == original
    (temperature,) = data_keys
    assert temperature["name"] == "airTemperature"
    assert temperature["label"] == "ATMOS 41 air temperature"
    assert temperature["units"] == "°F"
    assert temperature["decimals"] == 1
    assert temperature["usePostProcessing"] is True
    assert temperature["postFuncBody"] == specs.CELSIUS_TO_FAHRENHEIT_POST_FUNC

    (solar,) = policy.build_line_data_keys(
        template,
        specs.BROADBAND_SOLAR_SERIES_SPECS,
    )
    assert solar["name"] == "Solar"
    assert solar["label"] == "ATMOS 41 solar radiation (broadband)"
    assert solar["units"] == "W/m²"
    assert solar["decimals"] == 1
    assert solar["usePostProcessing"] is False
    assert "postFuncBody" not in solar


def test_data_key_template_uses_the_primary_direct_datasource_with_a_key() -> None:
    """Preserve the primary ATMOS template when comparison datasources are present."""
    data_key = _data_key_template()
    widget = {
        "config": {
            "datasources": [
                {"dataKeys": [data_key]},
                {"dataKeys": [{"name": "comparison"}]},
            ]
        }
    }

    assert policy.data_key_template(widget) is data_key
    with pytest.raises(
        ValueError,
        match="Weather widget must have a direct-device datasource",
    ):
        policy.data_key_template({"config": {"datasources": []}})
    with pytest.raises(ValueError, match="Weather widget has no data-key template"):
        policy.data_key_template({"config": {"datasources": [{"dataKeys": []}]}})


def test_configure_y_axes_clones_axis_policy_and_assigns_matching_series() -> None:
    """Keep axis templates detached and assign only explicitly mapped telemetry."""
    default_axis = {
        "id": "default",
        "label": "Template",
        "units": "metric",
        "ticks": {"show": True},
    }
    widget = {
        "config": {
            "settings": {"yAxes": {"default": default_axis}},
            "datasources": [
                {
                    "dataKeys": [
                        {"name": "Strikes", "settings": {"yAxisId": "default"}},
                        {"name": "StrikeDistance", "settings": {"yAxisId": "default"}},
                    ]
                }
            ],
        }
    }

    policy.configure_y_axes(
        widget,
        specs.LIGHTNING_AXIS_SPECS,
        specs.LIGHTNING_KEY_AXES,
    )

    axes = widget["config"]["settings"]["yAxes"]
    assert default_axis["id"] == "default"
    assert axes["strikes"] == {
        **default_axis,
        "id": "strikes",
        "label": "Strikes",
        "position": "left",
        "units": "count",
        "decimals": 0,
    }
    assert axes["distance"] == {
        **default_axis,
        "id": "distance",
        "label": "Distance",
        "position": "right",
        "units": "mi",
        "decimals": 1,
    }
    data_keys = widget["config"]["datasources"][0]["dataKeys"]
    assert [key["settings"]["yAxisId"] for key in data_keys] == ["strikes", "distance"]


def test_rainfall_policy_updates_rolling_axes_and_legend() -> None:
    """Keep interval and both rolling-rainfall semantics in one direct owner."""
    data_keys = policy.build_line_data_keys(
        _data_key_template(),
        specs.RAINFALL_SERIES_SPECS,
    )
    rainfall = {
        "config": {
            "settings": {
                "yAxes": {"default": {"id": "default"}},
                "legendConfig": {},
            },
            "datasources": [{"dataKeys": data_keys}],
        }
    }

    policy.configure_rainfall_legend(rainfall)
    policy.configure_y_axes(rainfall, specs.RAINFALL_AXIS_SPECS, {})
    policy.configure_rolling_rainfall(rainfall)

    interval, rolling_24h, rolling_10d = data_keys
    assert interval["settings"]["yAxisId"] == "rainfallInterval"
    assert [rolling_24h["name"], rolling_10d["name"]] == [
        "rainfallRolling24h",
        "rainfallRolling10d",
    ]
    for rolling in (rolling_24h, rolling_10d):
        assert rolling["settings"]["yAxisId"] == "rainfallRolling"
        assert rolling["postFuncBody"] == specs.MILLIMETERS_TO_INCHES_POST_FUNC
    assert rainfall["config"]["settings"]["legendConfig"] == {
        "showMin": False,
        "showMax": True,
        "showAvg": False,
        "showTotal": False,
        "showLatest": True,
    }


def test_wind_speed_policy_changes_only_the_speed_series() -> None:
    """Preserve the direction key while converting the wind-card speed display."""
    direction = {"name": "windDirection", "units": "°"}
    speed = {"name": "windSpeed", "units": "m/s", "decimals": 2}
    widget = {"config": {"datasources": [{"dataKeys": [direction, speed]}]}}

    policy.configure_wind_speed_series(widget)

    assert direction == {"name": "windDirection", "units": "°"}
    assert speed == {
        "name": "windSpeed",
        "units": "mph",
        "decimals": 1,
        "usePostProcessing": True,
        "postFuncBody": specs.METERS_PER_SECOND_TO_MPH_POST_FUNC,
    }


def test_widget_owner_consumes_direct_chart_owners_without_reexporting_them() -> None:
    """Keep widget composition dependent on, but distinct from, both chart owners."""
    source = Path(widgets.__file__).read_text(encoding="utf-8")

    assert "weather_station_chart_policy import" in source
    assert "weather_station_chart_specs import" in source
    assert "_build_line_data_keys(" in source
    assert "_configure_y_axes(" in source
    assert "_configure_rolling_rainfall(" in source
    assert "LineSeriesSpec(" not in source
    assert "def _line_data_keys(" not in source
    assert "configure_selected_window_cumulative_rainfall" not in source
    for policy_name in policy.__all__:
        assert policy_name not in widgets.__dict__
    for spec_name in specs.__all__:
        assert spec_name not in widgets.__dict__
