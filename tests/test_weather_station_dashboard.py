"""Regression coverage for the tracked ATMOS 41 ThingsBoard dashboard contract."""

from __future__ import annotations

from pathlib import Path

from dashboard.thingsboard import (
    weather_station_dashboard_generation as weather_dashboard_generation,
)
from dashboard.thingsboard.weather_station_dashboard_generation import (
    build_weather_station_dashboard,
)
from dashboard.thingsboard.gdd_daily_contract import KSTS_DEVICE_ID
from dashboard.thingsboard.weather_station_chart_specs import (
    CELSIUS_TO_FAHRENHEIT_POST_FUNC,
    KILOMETERS_TO_MILES_POST_FUNC,
    KILOPASCALS_TO_INHG_POST_FUNC,
    METERS_PER_SECOND_TO_MPH_POST_FUNC,
    MILLIMETERS_TO_INCHES_POST_FUNC,
)
from dashboard.thingsboard.weather_station_dashboard_widgets import (
    APOGEE_UV_DEVICE_ID,
    ORIENTATION_WIDGET_ID,
    PRESSURE_HUMIDITY_WIDGET_ID,
    RAINFALL_WIDGET_ID,
    RAIN_LIGHTNING_WIDGET_ID,
    SOLAR_WIDGET_ID,
    WEATHER_WIDGET_ID,
    WIND_COMPONENTS_WIDGET_ID,
    WIND_WIDGET_ID,
    build_weather_station_widgets,
)
from dashboard.thingsboard.gdd_daily_contract import (
    ATMOS41_DEVICE_ID as WEATHER_STATION_DEVICE_ID,
)
from scripts.json_helpers import load_json_object


def dashboard_widget_by_title(payload: dict[str, object], title: str) -> dict[str, object]:
    """Return one exported widget selected by its stable dashboard title.

    Args:
        payload: ThingsBoard dashboard export to inspect.
        title: Exact configured widget title.

    Returns:
        The matching object-shaped widget payload.

    Raises:
        AssertionError: If the dashboard has no matching widget.
    """

    configuration = payload["configuration"]
    assert isinstance(configuration, dict)
    widgets = configuration["widgets"]
    assert isinstance(widgets, dict)
    for widget in widgets.values():
        if isinstance(widget, dict) and widget.get("config", {}).get("title") == title:
            return widget
    raise AssertionError(f"Dashboard widget {title!r} was not found")


def test_weather_station_dashboard_uses_server_calculated_rolling_rainfall() -> None:
    """Keep interval rain distinct from both server-calculated rolling totals."""
    payload = load_json_object(Path("dashboard/thingsboard/weather_station.json"))
    widget = dashboard_widget_by_title(payload, "Rainfall")
    config = widget["config"]
    assert isinstance(config, dict)
    datasources = config["datasources"]
    assert isinstance(datasources, list) and len(datasources) == 1
    datasource = datasources[0]
    assert isinstance(datasource, dict)
    assert datasource["deviceId"] == WEATHER_STATION_DEVICE_ID

    interval_key, rolling_24h_key, rolling_10d_key = datasource["dataKeys"]
    assert [key["name"] for key in datasource["dataKeys"]] == [
        "atmos41Precipitation",
        "rainfallRolling24h",
        "rainfallRolling10d",
    ]
    assert interval_key["label"] == "Rainfall (interval)"
    assert interval_key["units"] == "in"
    assert interval_key["decimals"] == 3
    assert interval_key["settings"]["yAxisId"] == "rainfallInterval"
    assert interval_key["postFuncBody"] == MILLIMETERS_TO_INCHES_POST_FUNC
    assert rolling_24h_key["label"] == "Rolling rainfall (24 hours)"
    assert rolling_10d_key["label"] == "Rolling rainfall (10 days)"
    for rolling_key in (rolling_24h_key, rolling_10d_key):
        assert rolling_key["units"] == "in"
        assert rolling_key["decimals"] == 3
        assert rolling_key["settings"]["yAxisId"] == "rainfallRolling"
        assert rolling_key["usePostProcessing"] is True
        assert rolling_key["postFuncBody"] == MILLIMETERS_TO_INCHES_POST_FUNC
    axes = config["settings"]["yAxes"]
    assert axes["rainfallInterval"]["position"] == "left"
    assert axes["rainfallRolling"]["position"] == "right"
    assert all(axis["units"] == "in" for axis in axes.values())
    legend = config["settings"]["legendConfig"]
    assert legend["showMin"] is False
    assert legend["showMax"] is True
    assert legend["showAvg"] is False
    assert legend["showTotal"] is False
    assert legend["showLatest"] is True


def test_weather_station_dashboard_converts_metric_telemetry_to_imperial_units() -> None:
    """Convert values as well as labels while keeping the stored telemetry metric."""

    payload = load_json_object(Path("dashboard/thingsboard/weather_station.json"))
    widgets = payload["configuration"]["widgets"]

    temperature_sources = widgets[WEATHER_WIDGET_ID]["config"]["datasources"]
    assert [source["deviceId"] for source in temperature_sources] == [
        WEATHER_STATION_DEVICE_ID,
        KSTS_DEVICE_ID,
    ]
    atmos_temperature = temperature_sources[0]["dataKeys"][0]
    ksts_temperature = temperature_sources[1]["dataKeys"][0]
    assert atmos_temperature["label"] == "ATMOS 41 air temperature"
    assert ksts_temperature["label"] == "KSTS air temperature (5.43 mi)"
    assert all(key["units"] == "°F" for key in (atmos_temperature, ksts_temperature))
    assert all(
        key["postFuncBody"] == CELSIUS_TO_FAHRENHEIT_POST_FUNC
        for key in (atmos_temperature, ksts_temperature)
    )

    wind_keys = widgets[WIND_WIDGET_ID]["config"]["datasources"][0]["dataKeys"]
    assert wind_keys[1]["name"] == "windSpeed"
    assert wind_keys[1]["units"] == "mph"
    assert wind_keys[1]["postFuncBody"] == METERS_PER_SECOND_TO_MPH_POST_FUNC

    component_keys = widgets[WIND_COMPONENTS_WIDGET_ID]["config"]["datasources"][0]["dataKeys"]
    assert all(key["units"] == "mph" for key in component_keys)
    assert all(
        key["postFuncBody"] == METERS_PER_SECOND_TO_MPH_POST_FUNC for key in component_keys
    )

    pressure_keys = {
        key["name"]: key
        for key in widgets[PRESSURE_HUMIDITY_WIDGET_ID]["config"]["datasources"][0]["dataKeys"]
    }
    assert pressure_keys["relativeHumidity"]["units"] == "% RH"
    assert pressure_keys["relativeHumidity"]["usePostProcessing"] is False
    assert pressure_keys["humiditySensorTemperature"]["units"] == "°F"
    assert (
        pressure_keys["humiditySensorTemperature"]["postFuncBody"]
        == CELSIUS_TO_FAHRENHEIT_POST_FUNC
    )
    for name in ("vaporPressure", "atmosphericPressure"):
        assert pressure_keys[name]["units"] == "inHg"
        assert pressure_keys[name]["postFuncBody"] == KILOPASCALS_TO_INHG_POST_FUNC

    lightning_keys = {
        key["name"]: key
        for key in widgets[RAIN_LIGHTNING_WIDGET_ID]["config"]["datasources"][0]["dataKeys"]
    }
    assert lightning_keys["StrikeDistance"]["units"] == "mi"
    assert lightning_keys["StrikeDistance"]["postFuncBody"] == KILOMETERS_TO_MILES_POST_FUNC


def test_weather_station_dashboard_surfaces_normalized_and_derived_atmos41_fields() -> None:
    """Keep source telemetry plus the declared rolling-rainfall derivative visible."""
    payload = load_json_object(Path("dashboard/thingsboard/weather_station.json"))
    widgets = payload["configuration"]["widgets"]
    assert all(widget["id"] == widget_id for widget_id, widget in widgets.items())
    assert all(
        widget["config"]["useDashboardTimewindow"] is True for widget in widgets.values()
    )
    widget_keys = {
        widget_id: {
            key["name"] for key in widgets[widget_id]["config"]["datasources"][0]["dataKeys"]
        }
        for widget_id in (
            WIND_COMPONENTS_WIDGET_ID,
            PRESSURE_HUMIDITY_WIDGET_ID,
            RAINFALL_WIDGET_ID,
            RAIN_LIGHTNING_WIDGET_ID,
            ORIENTATION_WIDGET_ID,
        )
    }
    assert widget_keys[WIND_COMPONENTS_WIDGET_ID] == {
        "windSpeed",
        "gustWindSpeed",
        "northWindSpeed",
        "eastWindSpeed",
    }
    assert widget_keys[PRESSURE_HUMIDITY_WIDGET_ID] == {
        "relativeHumidity",
        "humiditySensorTemperature",
        "vaporPressure",
        "atmosphericPressure",
    }
    assert widget_keys[RAINFALL_WIDGET_ID] == {
        "atmos41Precipitation",
        "rainfallRolling24h",
        "rainfallRolling10d",
    }
    assert widget_keys[RAIN_LIGHTNING_WIDGET_ID] == {"Strikes", "StrikeDistance"}
    lightning_keys = {
        key["name"]: key
        for key in widgets[RAIN_LIGHTNING_WIDGET_ID]["config"]["datasources"][0]["dataKeys"]
    }
    assert lightning_keys["Strikes"]["settings"]["yAxisId"] == "strikes"
    assert lightning_keys["StrikeDistance"]["settings"]["yAxisId"] == "distance"
    assert widget_keys[ORIENTATION_WIDGET_ID] == {"xOrientation", "yOrientation"}
    assert payload["configuration"]["timewindow"]["aggregation"] == {
        "type": "NONE",
        "limit": 25000,
    }


def test_weather_station_dashboard_compares_broadband_and_uv_a_solar_radiation() -> None:
    """Compare the co-mounted sensors without implying that they measure the same band."""

    payload = load_json_object(Path("dashboard/thingsboard/weather_station.json"))
    widget = payload["configuration"]["widgets"][SOLAR_WIDGET_ID]
    assert widget["config"]["title"] == "Solar Radiation"
    assert widget["typeFullFqn"] == "system.line_chart"
    atmos_source, apogee_source = widget["config"]["datasources"]
    assert atmos_source["deviceId"] == WEATHER_STATION_DEVICE_ID
    assert atmos_source["type"] == "device"
    assert len(atmos_source["dataKeys"]) == 1
    broadband_key = atmos_source["dataKeys"][0]
    assert broadband_key["name"] == "Solar"
    assert broadband_key["label"] == "ATMOS 41 solar radiation (broadband)"
    assert broadband_key["units"] == "W/m²"
    assert broadband_key["decimals"] == 1
    assert broadband_key["usePostProcessing"] is False

    assert apogee_source["deviceId"] == APOGEE_UV_DEVICE_ID
    assert apogee_source["name"] == "Apogee SU-221 UV"
    assert apogee_source["type"] == "device"
    assert len(apogee_source["dataKeys"]) == 1
    uv_key = apogee_source["dataKeys"][0]
    assert uv_key["name"] == "data_uv_a_irradiance_w_m2"
    assert uv_key["label"] == "Apogee SU-221 irradiance (UV-A)"
    assert uv_key["units"] == "W/m²"
    assert uv_key["decimals"] == 3
    assert uv_key["usePostProcessing"] is False
    assert "postFuncBody" not in uv_key
    layout = payload["configuration"]["states"]["default"]["layouts"]["main"]["widgets"][
        SOLAR_WIDGET_ID
    ]
    assert layout == {
        "sizeX": 24,
        "sizeY": 8,
        "mobileHeight": None,
        "row": 30,
        "col": 0,
    }


def test_weather_dashboard_generator_replaces_stale_widgets_with_canonical_devices() -> None:
    """Generate the full dashboard from the exported device-bound weather template."""
    generated = build_weather_station_dashboard(
        load_json_object(Path("dashboard/thingsboard/weather_station.json"))
    )
    widgets = generated["configuration"]["widgets"]
    assert len(widgets) == 8
    for widget_id, widget in widgets.items():
        assert widget["id"] == widget_id
        assert widget["config"]["datasources"][0]["deviceId"] == WEATHER_STATION_DEVICE_ID
    assert widgets[WEATHER_WIDGET_ID]["config"]["datasources"][1]["deviceId"] == KSTS_DEVICE_ID
    assert (
        widgets[SOLAR_WIDGET_ID]["config"]["datasources"][1]["deviceId"] == APOGEE_UV_DEVICE_ID
    )


def test_weather_dashboard_generator_is_idempotent_for_the_tracked_export() -> None:
    """Keep the complete checked-in dashboard payload stable across regeneration."""

    source = load_json_object(Path("dashboard/thingsboard/weather_station.json"))

    assert build_weather_station_dashboard(source) == source


def test_weather_widget_owner_builds_the_complete_device_bound_widget_set() -> None:
    """Build weather content through its direct owner without export composition."""

    source = load_json_object(Path("dashboard/thingsboard/weather_station.json"))
    source_widgets = source["configuration"]["widgets"]

    widgets = build_weather_station_widgets(
        source_widgets[WEATHER_WIDGET_ID],
        source_widgets[WIND_WIDGET_ID],
    )

    assert list(widgets) == [
        WEATHER_WIDGET_ID,
        WIND_WIDGET_ID,
        WIND_COMPONENTS_WIDGET_ID,
        PRESSURE_HUMIDITY_WIDGET_ID,
        RAINFALL_WIDGET_ID,
        RAIN_LIGHTNING_WIDGET_ID,
        ORIENTATION_WIDGET_ID,
        SOLAR_WIDGET_ID,
    ]
    assert all(
        widget["config"]["datasources"][0]["deviceId"] == WEATHER_STATION_DEVICE_ID
        for widget in widgets.values()
    )
    assert widgets[WEATHER_WIDGET_ID]["config"]["datasources"][1]["deviceId"] == KSTS_DEVICE_ID
    assert (
        widgets[SOLAR_WIDGET_ID]["config"]["datasources"][1]["deviceId"] == APOGEE_UV_DEVICE_ID
    )


def test_weather_dashboard_generator_does_not_reexport_widget_owner_contract() -> None:
    """Keep widget construction and constants off the export-composition surface."""

    retired_generator_names = {
        "CELSIUS_TO_FAHRENHEIT_POST_FUNC",
        "WEATHER_WIDGET_ID",
        "build_weather_station_widgets",
        "_configure_line_widget",
        "_configure_rainfall_legend",
        "_configure_rolling_rainfall",
        "_configure_y_axes",
        "_data_key_template",
        "_line_data_keys",
    }

    assert all(
        not hasattr(weather_dashboard_generation, name) for name in retired_generator_names
    )


def test_weather_dashboard_generator_preserves_saved_widget_layout() -> None:
    """Do not overwrite a user-arranged Weather Station dashboard layout."""
    source = load_json_object(Path("dashboard/thingsboard/weather_station.json"))
    expected = {"sizeX": 8, "sizeY": 9, "mobileHeight": 4, "row": 42, "col": 15}
    source["configuration"]["states"]["default"]["layouts"]["main"]["widgets"][
        RAINFALL_WIDGET_ID
    ] = expected

    generated = build_weather_station_dashboard(source)

    layout = generated["configuration"]["states"]["default"]["layouts"]["main"]["widgets"][
        RAINFALL_WIDGET_ID
    ]
    assert layout == expected
    widget = generated["configuration"]["widgets"][RAINFALL_WIDGET_ID]
    assert {key: widget[key] for key in expected} == expected
