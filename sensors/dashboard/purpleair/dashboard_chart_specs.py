"""Define immutable PurpleAir chart and telemetry-series specifications.

This module owns dashboard identity, sensor correction functions, telemetry bindings, and
stable grid placement. Mutable ThingsBoard widget and dashboard transformation remains in
:mod:`sensors.dashboard.purpleair.dashboard_generation`.
"""

from __future__ import annotations

from dataclasses import dataclass


DASHBOARD_TITLE = "PurpleAir — Iron Horse Vineyards"
DASHBOARD_DESCRIPTION = (
    "Public, read-only vineyard air-quality observations from PurpleAir sensor 286076. "
    "Particulate charts preserve the independent A and B laser-counter channels; "
    "environmental charts compare raw and simple-corrected PurpleAir readings with the "
    "nearby ATMOS 41 weather station."
)
ESTIMATED_TEMPERATURE_POST_FUNC = """var fahrenheit = Number(value);
return isFinite(fahrenheit) ? fahrenheit - 8 : null;"""
ESTIMATED_HUMIDITY_POST_FUNC = """var humidity = Number(value);
return isFinite(humidity) ? Math.min(100, humidity + 4) : null;"""
ATMOS41_TEMPERATURE_POST_FUNC = """var celsius = Number(value);
return isFinite(celsius) ? (celsius * 9 / 5) + 32 : null;"""


@dataclass(frozen=True)
class SeriesSpec:
    """One telemetry series rendered by a generated chart.

    Attributes:
        key: ThingsBoard telemetry key.
        label: Human-readable legend label.
        color: CSS color used for the plotted series.
        source: Datasource family, either ``purpleair`` or ``atmos41``.
        post_func_body: Optional ThingsBoard value post-processing body.
    """

    key: str
    label: str
    color: str
    source: str = "purpleair"
    post_func_body: str | None = None


@dataclass(frozen=True)
class ChartSpec:
    """One generated chart and its deterministic grid placement.

    Attributes:
        slug: Stable widget-ID suffix.
        title: Chart title.
        units: Display units shared by the chart series.
        decimals: Number of decimal places shown for values.
        size_x: Dashboard grid width.
        size_y: Dashboard grid height.
        row: Dashboard grid row.
        col: Dashboard grid column.
        series: Ordered telemetry series rendered by the chart.
    """

    slug: str
    title: str
    units: str
    decimals: int
    size_x: int
    size_y: int
    row: int
    col: int
    series: tuple[SeriesSpec, ...]


_CHANNEL_A = "#7E57C2"
_CHANNEL_B = "#26A69A"
CHART_SPECS = (
    ChartSpec(
        "pm2-5",
        "PM2.5 - atmospheric estimate",
        "µg/m³",
        1,
        24,
        8,
        0,
        0,
        (
            SeriesSpec("pm2_5AtmA", "Channel A", _CHANNEL_A),
            SeriesSpec("pm2_5AtmB", "Channel B", _CHANNEL_B),
        ),
    ),
    ChartSpec(
        "pm1-0",
        "PM1.0 - atmospheric estimate",
        "µg/m³",
        1,
        12,
        8,
        8,
        0,
        (
            SeriesSpec("pm1_0AtmA", "Channel A", _CHANNEL_A),
            SeriesSpec("pm1_0AtmB", "Channel B", _CHANNEL_B),
        ),
    ),
    ChartSpec(
        "pm10-0",
        "PM10 - atmospheric estimate",
        "µg/m³",
        1,
        12,
        8,
        8,
        12,
        (
            SeriesSpec("pm10_0AtmA", "Channel A", _CHANNEL_A),
            SeriesSpec("pm10_0AtmB", "Channel B", _CHANNEL_B),
        ),
    ),
    ChartSpec(
        "temperature",
        "Temperature - PurpleAir vs ATMOS 41",
        "°F",
        1,
        12,
        8,
        16,
        0,
        (
            SeriesSpec("temperatureF", "PurpleAir operating", "#EF5350"),
            SeriesSpec(
                "temperatureF",
                "PurpleAir estimated ambient (−8°F)",
                "#FB8C00",
                post_func_body=ESTIMATED_TEMPERATURE_POST_FUNC,
            ),
            SeriesSpec(
                "airTemperature",
                "ATMOS 41 reference",
                "#43A047",
                source="atmos41",
                post_func_body=ATMOS41_TEMPERATURE_POST_FUNC,
            ),
        ),
    ),
    ChartSpec(
        "humidity",
        "Relative humidity - PurpleAir vs ATMOS 41",
        "% RH",
        1,
        12,
        8,
        16,
        12,
        (
            SeriesSpec("humidityPct", "PurpleAir operating", "#42A5F5"),
            SeriesSpec(
                "humidityPct",
                "PurpleAir estimated ambient (+4 points)",
                "#7E57C2",
                post_func_body=ESTIMATED_HUMIDITY_POST_FUNC,
            ),
            SeriesSpec(
                "relativeHumidity",
                "ATMOS 41 reference",
                "#43A047",
                source="atmos41",
            ),
        ),
    ),
    ChartSpec(
        "pressure",
        "Barometric pressure",
        "mbar",
        1,
        12,
        8,
        24,
        0,
        (SeriesSpec("pressureMb", "Pressure", "#8D6E63"),),
    ),
    ChartSpec(
        "confidence",
        "Sensor confidence",
        "%",
        0,
        12,
        8,
        24,
        12,
        (SeriesSpec("confidencePct", "Confidence", "#43A047"),),
    ),
)


__all__ = [
    "ATMOS41_TEMPERATURE_POST_FUNC",
    "CHART_SPECS",
    "DASHBOARD_DESCRIPTION",
    "DASHBOARD_TITLE",
    "ESTIMATED_HUMIDITY_POST_FUNC",
    "ESTIMATED_TEMPERATURE_POST_FUNC",
    "ChartSpec",
    "SeriesSpec",
]
