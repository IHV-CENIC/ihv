"""Regression coverage for the ATMOS 41 growing-degree-day dashboard."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import dashboard.thingsboard.growing_degree_days_dashboard_generation as generation
import dashboard.thingsboard.gdd_dashboard_layout as layout_owner
import dashboard.thingsboard.gdd_dashboard_timewindow as timewindow_owner
import dashboard.thingsboard.gdd_dashboard_widgets as widget_owner
from dashboard.thingsboard.gdd_daily_contract import (
    ATMOS41_DEVICE_ID,
    DAY_MS,
    KSTS_DEVICE_ID,
    LATEST_GDD_SEASON_YEAR,
    TIMEZONE_NAME,
    season_bounds,
)
from dashboard.thingsboard.gdd_dashboard_series import (
    ATMOS_AVAILABLE_YEAR_POST_FUNC,
    SEASON_TEMPERATURE_POST_FUNC,
)
from dashboard.thingsboard.gdd_dashboard_widgets import (
    GDD_YEAR_SELECTOR_WIDGET_ID,
    GDD_WIDGET_ID,
    MULTI_YEAR_WIDGET_ID,
    TEMPERATURE_WIDGET_ID,
    TEMPERATURE_YEAR_SELECTOR_WIDGET_ID,
)
from dashboard.thingsboard.growing_degree_days_dashboard_generation import (
    build_growing_degree_days_dashboard,
)
from dashboard.thingsboard.hybrid_gdd_records import (
    CUMULATIVE_GDD_KEY,
    DAILY_GDD_KEY,
)
from dashboard.thingsboard.ksts_archive_normalization import (
    KSTS_CUMULATIVE_GDD_KEY,
    KSTS_DAILY_GDD_KEY,
)
from dashboard.thingsboard.gdd_year_selector_widget import (
    WIDGET_TYPE_FULL_FQN,
    year_windows,
)
from dashboard.thingsboard.gdd_multi_year_widget import (
    WIDGET_TYPE_FULL_FQN as MULTI_YEAR_WIDGET_TYPE_FULL_FQN,
    comparison_timewindow,
)
from scripts.json_helpers import load_json_object


GDD_DASHBOARD_PATH = Path("dashboard/thingsboard/growing_degree_days.json")
WEATHER_DASHBOARD_PATH = Path("dashboard/thingsboard/weather_station.json")


def _run_post_function(
    body: str,
    points: list[tuple[str, object]],
    *,
    initial_previous: object = None,
    initial_time: str | None = None,
) -> list[object]:
    """Execute one ThingsBoard data-key post-processing body in point order."""

    runner = "\n".join(
        (
            "const points = JSON.parse(process.argv[1]);",
            "const postProcess = new Function('time', 'value', 'prevValue', 'timePrev', "
            "'prevOrigValue', process.argv[2]);",
            "let previous = JSON.parse(process.argv[3]);",
            "let previousTime = process.argv[4] === 'null' ? null : "
            "Date.parse(process.argv[4]);",
            "const result = points.map(([time, value]) => {",
            "  const timestamp = Date.parse(time);",
            "  previous = postProcess(timestamp, value, previous, previousTime, null);",
            "  previousTime = timestamp;",
            "  return previous;",
            "});",
            "console.log(JSON.stringify(result));",
        )
    )
    result = subprocess.run(
        [
            "node",
            "--input-type=commonjs",
            "--eval",
            runner,
            json.dumps(points),
            body,
            json.dumps(initial_previous),
            initial_time if initial_time is not None else "null",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)
    assert isinstance(payload, list)
    return payload


def _widget(payload: dict[str, object], widget_id: str) -> dict[str, object]:
    """Return one generated widget by its stable ID."""

    configuration = payload["configuration"]
    assert isinstance(configuration, dict)
    widgets = configuration["widgets"]
    assert isinstance(widgets, dict)
    widget = widgets[widget_id]
    assert isinstance(widget, dict)
    return widget


def test_tracked_gdd_dashboard_is_reproducible_from_weather_station_schema() -> None:
    """Keep the checked-in dashboard synchronized with its stable generator."""

    source = load_json_object(WEATHER_DASHBOARD_PATH)

    assert build_growing_degree_days_dashboard(source) == load_json_object(GDD_DASHBOARD_PATH)


def test_tracked_gdd_dashboard_is_safe_as_its_own_generation_source() -> None:
    """Allow regeneration after the datasource-free year selector has been added."""

    source = load_json_object(GDD_DASHBOARD_PATH)

    assert build_growing_degree_days_dashboard(source) == source


def test_gdd_generator_composes_direct_widget_and_layout_owners() -> None:
    """Keep chart and placement policy out of the export composition root."""

    source = Path(generation.__file__).read_text(encoding="utf-8")

    assert "_build_gdd_dashboard_widgets(" in source
    assert "_build_gdd_dashboard_layout(" in source
    assert "clone_timeseries_widget_shell" not in source
    assert "clone_layout_cell" not in source
    assert "retarget_datasource" not in source
    assert not hasattr(widget_owner, "GddDashboardContent")
    assert not hasattr(widget_owner, "build_gdd_dashboard_content")
    assert layout_owner.__all__ == ["build_gdd_dashboard_layout"]
    assert "build_gdd_dashboard_widgets" in widget_owner.__all__
    assert "gdd_daily_contract import" in Path(widget_owner.__file__).read_text(
        encoding="utf-8"
    )
    timewindow_source = Path(timewindow_owner.__file__).read_text(encoding="utf-8")
    assert "gdd_daily_contract import" in timewindow_source
    assert "gdd_dashboard_widgets import" not in timewindow_source
    for retired_widget_export in (
        "DAY_MS",
        "NWS_REFERENCE_DEVICE_ID",
        "SEASON_END_MONTH",
        "SEASON_START_MONTH",
        "SEASON_YEAR",
        "TIMEZONE",
        "WEATHER_STATION_DEVICE_ID",
    ):
        assert not hasattr(widget_owner, retired_widget_export)
    for retired_export in (
        "ATMOS_AVAILABLE_YEAR_POST_FUNC",
        "GDD_YEAR_SELECTOR_WIDGET_ID",
        "GDD_WIDGET_ID",
        "MULTI_YEAR_WIDGET_ID",
        "SEASON_TEMPERATURE_POST_FUNC",
        "TEMPERATURE_WIDGET_ID",
        "TEMPERATURE_YEAR_SELECTOR_WIDGET_ID",
        "WEATHER_STATION_DEVICE_ID",
        "build_gdd_dashboard_layout",
        "build_gdd_dashboard_widgets",
    ):
        assert not hasattr(generation, retired_export)


def test_gdd_dashboard_uses_locked_daily_january_through_september_aggregation() -> None:
    """Protect the daily-mean input needed by both GDD post-processing series."""

    payload = load_json_object(GDD_DASHBOARD_PATH)
    assert payload["title"] == "Growing Degree Days"
    assert payload["name"] == "Growing Degree Days"
    assert not {
        "assignedCustomers",
        "createdTime",
        "externalId",
        "id",
        "tenantId",
        "version",
    }.intersection(payload)

    configuration = payload["configuration"]
    assert configuration["settings"]["showDashboardTimewindow"] is False
    assert configuration["settings"]["showEntitiesSelect"] is False
    timewindow = configuration["timewindow"]
    assert timewindow["selectedTab"] == 1
    assert timewindow["history"]["historyType"] == 1
    expected_start, expected_end = season_bounds(LATEST_GDD_SEASON_YEAR)
    assert timewindow["history"]["fixedTimewindow"] == {
        "startTimeMs": int(expected_start.timestamp() * 1000),
        "endTimeMs": int(expected_end.timestamp() * 1000) - 1,
    }
    assert timewindow["aggregation"] == {
        "type": "AVG",
        "interval": DAY_MS,
        "limit": 400,
    }
    assert timewindow["hideAggregation"] is True
    assert timewindow["hideAggInterval"] is True
    assert timewindow["timezone"] == TIMEZONE_NAME


def test_gdd_dashboard_has_two_cumulative_lines_and_two_daily_bars() -> None:
    """Compare corrected ATMOS and KSTS cumulative and daily GDD directly."""

    payload = load_json_object(GDD_DASHBOARD_PATH)
    gdd_widget = _widget(payload, GDD_WIDGET_ID)
    config = gdd_widget["config"]
    assert config["title"] == "Growing Degree Days — base 50 °F (Jan 1–Sep 30)"
    datasource = config["datasources"][0]
    assert datasource["deviceId"] == ATMOS41_DEVICE_ID
    assert len(datasource["dataKeys"]) == 2
    cumulative, daily = datasource["dataKeys"]
    assert cumulative["name"] == CUMULATIVE_GDD_KEY
    assert cumulative["label"] == "Corrected ATMOS cumulative GDD"
    assert cumulative["units"] == "°F-day"
    assert cumulative["settings"]["type"] == "line"
    assert cumulative["settings"]["yAxisId"] == "seasonalGdd"
    assert cumulative["usePostProcessing"] is True
    assert cumulative["postFuncBody"] == ATMOS_AVAILABLE_YEAR_POST_FUNC
    assert daily["name"] == DAILY_GDD_KEY
    assert daily["label"] == "Corrected ATMOS daily GDD"
    assert daily["settings"]["type"] == "bar"
    assert daily["settings"]["yAxisId"] == "dailyGdd"
    assert daily["usePostProcessing"] is True
    assert daily["postFuncBody"] == ATMOS_AVAILABLE_YEAR_POST_FUNC
    assert config["settings"]["yAxes"]["dailyGdd"]["position"] == "left"
    assert config["settings"]["yAxes"]["seasonalGdd"]["position"] == "right"
    nws_datasource = config["datasources"][1]
    assert nws_datasource["deviceId"] == KSTS_DEVICE_ID
    assert nws_datasource["name"] == "NWS KSTS (5.43 mi)"
    assert len(nws_datasource["dataKeys"]) == 2
    nws_cumulative, nws_daily = nws_datasource["dataKeys"]
    assert nws_cumulative["name"] == KSTS_CUMULATIVE_GDD_KEY
    assert nws_cumulative["label"] == "KSTS cumulative GDD"
    assert nws_cumulative["usePostProcessing"] is False
    assert nws_cumulative["settings"]["yAxisId"] == "seasonalGdd"
    assert nws_daily["name"] == KSTS_DAILY_GDD_KEY
    assert nws_daily["label"] == "KSTS daily GDD"
    assert nws_daily["settings"]["type"] == "bar"
    assert nws_daily["settings"]["yAxisId"] == "dailyGdd"
    assert nws_daily["usePostProcessing"] is False

    temperature = _widget(payload, TEMPERATURE_WIDGET_ID)
    temperature_key = temperature["config"]["datasources"][0]["dataKeys"][0]
    assert temperature["config"]["title"] == "Daily Mean Air Temperature (GDD input)"
    assert temperature_key["name"] == "airTemperature"
    assert temperature_key["units"] == "°C"
    assert temperature_key["postFuncBody"] == SEASON_TEMPERATURE_POST_FUNC
    nws_temperature_datasource = temperature["config"]["datasources"][1]
    assert nws_temperature_datasource["deviceId"] == KSTS_DEVICE_ID
    assert nws_temperature_datasource["name"] == "NWS KSTS (5.43 mi)"
    nws_temperature = nws_temperature_datasource["dataKeys"][0]
    assert nws_temperature["name"] == "airTemperature"
    assert nws_temperature["label"] == "KSTS daily mean (5.43 mi)"
    assert nws_temperature["postFuncBody"] == SEASON_TEMPERATURE_POST_FUNC


def test_gdd_dashboard_embeds_a_synchronized_year_selector_in_each_chart() -> None:
    """Expose 2020-2026 inside both cards without a standalone selector card."""

    payload = load_json_object(GDD_DASHBOARD_PATH)
    selectors = [
        _widget(payload, GDD_YEAR_SELECTOR_WIDGET_ID),
        _widget(payload, TEMPERATURE_YEAR_SELECTOR_WIDGET_ID),
    ]
    for selector in selectors:
        assert selector["typeFullFqn"] == WIDGET_TYPE_FULL_FQN
        assert selector["sizeX"] == 7
        assert selector["sizeY"] == 2
        assert selector["config"]["settings"] == {
            "defaultYear": 2026,
            "yearWindows": year_windows(),
        }
        assert selector["config"]["backgroundColor"] == "rgba(255, 255, 255, 0)"
        assert selector["config"]["dropShadow"] is False
    layouts = payload["configuration"]["states"]["default"]["layouts"]["main"]["widgets"]
    assert layouts[GDD_YEAR_SELECTOR_WIDGET_ID] == {
        "sizeX": 7,
        "sizeY": 2,
        "mobileHeight": None,
        "row": 0,
        "col": 17,
    }
    assert layouts[TEMPERATURE_YEAR_SELECTOR_WIDGET_ID] == {
        "sizeX": 7,
        "sizeY": 2,
        "mobileHeight": None,
        "row": 14,
        "col": 17,
    }
    assert layouts[GDD_WIDGET_ID]["row"] == 0
    assert layouts[TEMPERATURE_WIDGET_ID]["row"] == 14
    assert layouts[MULTI_YEAR_WIDGET_ID]["row"] == 24


def test_gdd_dashboard_adds_an_independent_multi_year_comparison_card() -> None:
    """Overlay all KSTS seasons and corrected ATMOS only where it is available."""

    payload = load_json_object(GDD_DASHBOARD_PATH)
    comparison = _widget(payload, MULTI_YEAR_WIDGET_ID)
    config = comparison["config"]

    assert comparison["typeFullFqn"] == MULTI_YEAR_WIDGET_TYPE_FULL_FQN
    assert comparison["type"] == "timeseries"
    assert config["title"] == "Multi-year Cumulative GDD Comparison"
    assert config["useDashboardTimewindow"] is False
    assert config["timewindow"] == comparison_timewindow()
    assert config["settings"]["atmosYears"] == [2026]

    ksts, atmos = config["datasources"]
    assert ksts["deviceId"] == KSTS_DEVICE_ID
    assert ksts["dataKeys"][0]["name"] == KSTS_CUMULATIVE_GDD_KEY
    assert ksts["dataKeys"][0]["label"] == "KSTS cumulative GDD"
    assert atmos["deviceId"] == ATMOS41_DEVICE_ID
    assert atmos["dataKeys"][0]["name"] == CUMULATIVE_GDD_KEY
    assert atmos["dataKeys"][0]["label"] == "Corrected ATMOS cumulative GDD"


def test_temperature_post_function_keeps_only_visible_season() -> None:
    """Keep the audit chart scoped to the visible January-through-September season."""

    points = [
        ("2026-02-28T20:00:00-08:00", 20),
        ("2026-03-01T12:00:00-08:00", 20),
        ("2026-03-02T12:00:00-08:00", 5),
        ("2026-03-03T12:00:00-08:00", 15),
        ("2026-03-04T12:00:00-08:00", "not-a-number"),
        ("2026-09-30T12:00:00-07:00", 20),
        ("2026-10-01T12:00:00-07:00", 25),
    ]

    assert _run_post_function(SEASON_TEMPERATURE_POST_FUNC, points) == [
        20,
        20,
        5,
        15,
        None,
        20,
        None,
    ]


def test_corrected_atmos_is_hidden_for_years_without_in_season_sensor_data() -> None:
    """Show KSTS alone before the ATMOS sensor has January-September coverage."""

    points = [
        ("2025-06-01T12:00:00-07:00", 500),
        ("2026-06-01T12:00:00-07:00", 600),
    ]

    assert _run_post_function(ATMOS_AVAILABLE_YEAR_POST_FUNC, points) == [None, 600]
