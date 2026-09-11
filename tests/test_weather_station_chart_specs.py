"""Unit and ownership-boundary coverage for Weather Station chart specifications."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

import sensors.dashboard.thingsboard.weather_station_chart_policy as policy
import sensors.dashboard.thingsboard.weather_station_chart_specs as specs


def test_series_catalog_preserves_dashboard_groups_and_immutable_records() -> None:
    """Keep stable telemetry ordering in frozen specification records."""
    groups = (
        specs.AIR_TEMPERATURE_SERIES_SPECS,
        specs.KSTS_TEMPERATURE_SERIES_SPECS,
        specs.WIND_COMPONENT_SERIES_SPECS,
        specs.PRESSURE_HUMIDITY_SERIES_SPECS,
        specs.RAINFALL_SERIES_SPECS,
        specs.LIGHTNING_SERIES_SPECS,
        specs.ORIENTATION_SERIES_SPECS,
        specs.BROADBAND_SOLAR_SERIES_SPECS,
        specs.UV_A_SERIES_SPECS,
    )

    assert [[series.name for series in group] for group in groups] == [
        ["airTemperature"],
        ["airTemperature"],
        ["windSpeed", "gustWindSpeed", "northWindSpeed", "eastWindSpeed"],
        [
            "relativeHumidity",
            "humiditySensorTemperature",
            "vaporPressure",
            "atmosphericPressure",
        ],
        ["atmos41Precipitation", "rainfallRolling24h", "rainfallRolling10d"],
        ["Strikes", "StrikeDistance"],
        ["xOrientation", "yOrientation"],
        ["Solar"],
        ["data_uv_a_irradiance_w_m2"],
    ]
    assert all(
        isinstance(series, specs.LineSeriesSpec) for group in groups for series in group
    )
    with pytest.raises(FrozenInstanceError):
        specs.AIR_TEMPERATURE_SERIES_SPECS[0].label = "Changed"


def test_axis_catalog_assigns_only_declared_lightning_axes() -> None:
    """Keep telemetry-to-axis mappings within the typed axis catalog."""
    lightning_axis_ids = {axis.axis_id for axis in specs.LIGHTNING_AXIS_SPECS}

    assert lightning_axis_ids == {"strikes", "distance"}
    assert set(specs.LIGHTNING_KEY_AXES.values()) <= lightning_axis_ids
    assert [axis.axis_id for axis in specs.RAINFALL_AXIS_SPECS] == [
        "rainfallInterval",
        "rainfallRolling",
    ]


def test_chart_policy_does_not_reexport_the_specification_catalog() -> None:
    """Prevent mutable payload policy from becoming an aggregate chart facade."""
    source = Path(policy.__file__).read_text(encoding="utf-8")

    assert "LineSeriesSpec(" not in source
    assert "AxisSpec(" not in source
    assert set(policy.__all__) == {
        "build_line_data_keys",
        "configure_rainfall_legend",
        "configure_rolling_rainfall",
        "configure_wind_speed_series",
        "configure_y_axes",
        "data_key_template",
    }
    for name in specs.__all__:
        assert name not in policy.__dict__
