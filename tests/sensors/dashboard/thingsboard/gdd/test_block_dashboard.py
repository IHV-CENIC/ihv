"""Regression coverage for the generated block growing-degree-day dashboard."""

from __future__ import annotations

import sys
from pathlib import Path

import sensors.dashboard.thingsboard.gdd.block_dashboard_generation as generation_owner
import sensors.dashboard.thingsboard.gdd.block_dashboard_widgets as composition_owner
from sensors.thingsboard.gdd.block_materialization import (
    BLOCK_CUMULATIVE_GDD_KEY,
    BLOCK_SOIL_CUMULATIVE_GDD_KEY,
    SOIL_CUMULATIVE_GDD_KEY,
)
from sensors.dashboard.thingsboard.gdd.block_dashboard_generation import (
    DASHBOARD_DESCRIPTION,
    build_block_gdd_dashboard,
)
from sensors.dashboard.thingsboard.thingsboard_widget_shells import stable_widget_id
from sensors.thingsboard.gdd.daily_contract import (
    ATMOS41_DEVICE_ID,
    DAY_MS,
    KSTS_DEVICE_ID,
    LATEST_GDD_SEASON_YEAR,
    season_bounds,
)
from sensors.thingsboard.gdd.hybrid_records import CUMULATIVE_GDD_KEY
from sensors.thingsboard.gdd.ksts_archive_normalization import (
    KSTS_CUMULATIVE_GDD_KEY,
)
from common.io.json_helpers import load_json_object
from tests.support.thingsboard_test_support import dashboard_widget_by_id


OVERVIEW_WIDGET_ID = stable_widget_id("block-gdd", "overview")
SOIL_OVERVIEW_WIDGET_ID = stable_widget_id("block-gdd", "soil-overview")
CORRECTION_GUIDE_WIDGET_ID = stable_widget_id("block-gdd", "correction-guide")

DASHBOARD_PATH = Path("sensors/dashboard/thingsboard/block_growing_degree_days.json")
SOURCE_PATH = Path("sensors/dashboard/thingsboard/growing_degree_days.json")
INVENTORY_PATH = Path("sensors/thingsboard/thingsboard_telemetry_keys.json")
MAPPING_PATH = Path("sensors/data/device_block_map.json")


def test_block_gdd_content_has_one_complete_owner_surface() -> None:
    """Keep the private chart and guide stages behind complete content construction."""

    assert composition_owner.__all__ == [
        "BlockGddDashboardContent",
        "build_block_gdd_dashboard_content",
    ]
    for retired in ("detail", "overview", "guide"):
        assert not (
            Path(composition_owner.__file__).parent / f"block_gdd_dashboard_{retired}.py"
        ).exists()


def test_tracked_block_gdd_dashboard_is_reproducible() -> None:
    """Keep the tracked artifact synchronized with its live schemas and mapping."""

    generated = build_block_gdd_dashboard(
        load_json_object(SOURCE_PATH),
        load_json_object(INVENTORY_PATH),
        load_json_object(MAPPING_PATH),
    )

    assert generated == load_json_object(DASHBOARD_PATH)


def test_block_gdd_command_reuses_shared_success_adapter(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Preserve arguments, canonical output, and zero status without a local wrapper."""

    output = tmp_path / "generated" / "block-gdd.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "block-gdd",
            "--source",
            str(SOURCE_PATH),
            "--output",
            str(output),
        ],
    )

    assert generation_owner.main() == 0
    assert load_json_object(output) == load_json_object(DASHBOARD_PATH)


def test_overview_compares_four_corrected_blocks_with_atmos_and_ksts() -> None:
    """Expose the requested block average plus both independent reference curves."""

    payload = load_json_object(DASHBOARD_PATH)
    assert payload["title"] == "Block Growing Degree Days"
    assert payload["name"] == "Block Growing Degree Days"
    assert payload["configuration"]["description"] == DASHBOARD_DESCRIPTION
    overview = dashboard_widget_by_id(payload, OVERVIEW_WIDGET_ID)
    datasources = overview["config"]["datasources"]

    assert [source["name"] for source in datasources] == [
        "B North",
        "F",
        "Ca-Cc",
        "P",
        "ATMOS 41",
        "NWS KSTS (5.43 mi)",
    ]
    assert [source["dataKeys"][0]["name"] for source in datasources] == [
        BLOCK_CUMULATIVE_GDD_KEY,
        BLOCK_CUMULATIVE_GDD_KEY,
        BLOCK_CUMULATIVE_GDD_KEY,
        BLOCK_CUMULATIVE_GDD_KEY,
        CUMULATIVE_GDD_KEY,
        KSTS_CUMULATIVE_GDD_KEY,
    ]
    assert datasources[-2]["deviceId"] == ATMOS41_DEVICE_ID
    assert datasources[-1]["deviceId"] == KSTS_DEVICE_ID
    assert all(source["dataKeys"][0]["settings"]["type"] == "line" for source in datasources)
    assert all(
        source["dataKeys"][0]["settings"]["lineSettings"]["lineType"] == "dashed"
        for source in datasources
    )


def test_soil_overview_compares_four_corrected_blocks_with_air_references() -> None:
    """Expose the requested corrected block-soil comparison as its own overview."""

    payload = load_json_object(DASHBOARD_PATH)
    overview = dashboard_widget_by_id(payload, SOIL_OVERVIEW_WIDGET_ID)
    assert overview["config"]["title"] == ("Corrected Block Soil GDD vs ATMOS 41 and KSTS")
    datasources = overview["config"]["datasources"]
    assert [source["name"] for source in datasources] == [
        "B North",
        "F",
        "Ca-Cc",
        "P",
        "ATMOS 41",
        "NWS KSTS (5.43 mi)",
    ]
    assert [source["dataKeys"][0]["name"] for source in datasources] == [
        BLOCK_SOIL_CUMULATIVE_GDD_KEY,
        BLOCK_SOIL_CUMULATIVE_GDD_KEY,
        BLOCK_SOIL_CUMULATIVE_GDD_KEY,
        BLOCK_SOIL_CUMULATIVE_GDD_KEY,
        CUMULATIVE_GDD_KEY,
        KSTS_CUMULATIVE_GDD_KEY,
    ]
    assert [
        source["dataKeys"][0]["settings"]["lineSettings"]["lineType"] for source in datasources
    ] == [
        "solid",
        "solid",
        "solid",
        "solid",
        "dashed",
        "dashed",
    ]


def test_each_block_card_has_both_slopes_air_and_soil_plus_weather_station() -> None:
    """Protect the user-specified five-line block comparison contract."""

    payload = load_json_object(DASHBOARD_PATH)
    expected_device_ids = {
        "B North": [
            "59683b80-d6a0-11f0-a1a3-e14cbc7e2987",
            "12e628a0-d61b-11f0-a1a3-e14cbc7e2987",
            "f42feaa0-2966-11f1-8f07-39f8212df08f",
            "e7acadc0-d61b-11f0-a1a3-e14cbc7e2987",
            ATMOS41_DEVICE_ID,
        ],
        "F": [
            "64cd4150-d6a0-11f0-a1a3-e14cbc7e2987",
            "209fa5c0-d61b-11f0-a1a3-e14cbc7e2987",
            "25294cf0-2967-11f1-8f07-39f8212df08f",
            "d8ed0b40-d61b-11f0-a1a3-e14cbc7e2987",
            ATMOS41_DEVICE_ID,
        ],
        "Ca-Cc": [
            "1951d640-2967-11f1-8f07-39f8212df08f",
            "d3a50fb0-afca-11f0-b774-495d95d2e440",
            "6ab33770-afca-11f0-b774-495d95d2e440",
            "b3333ea0-afca-11f0-b774-495d95d2e440",
            ATMOS41_DEVICE_ID,
        ],
        "P": [
            "6103f7f0-afca-11f0-b774-495d95d2e440",
            "c0ca8dc0-afca-11f0-b774-495d95d2e440",
            "30bb5630-2967-11f1-8f07-39f8212df08f",
            "cc992ad0-afca-11f0-b774-495d95d2e440",
            ATMOS41_DEVICE_ID,
        ],
    }
    expected_labels = [
        "Upslope air GDD (corrected)",
        "Upslope soil GDD (corrected)",
        "Downslope air GDD (corrected)",
        "Downslope soil GDD (corrected)",
        "Weather Station GDD (corrected)",
    ]
    expected_keys = [
        CUMULATIVE_GDD_KEY,
        SOIL_CUMULATIVE_GDD_KEY,
        CUMULATIVE_GDD_KEY,
        SOIL_CUMULATIVE_GDD_KEY,
        CUMULATIVE_GDD_KEY,
    ]

    for block, device_ids in expected_device_ids.items():
        widget = dashboard_widget_by_id(payload, stable_widget_id("block-gdd", block))
        datasources = widget["config"]["datasources"]
        assert [source["deviceId"] for source in datasources] == device_ids
        assert [source["dataKeys"][0]["label"] for source in datasources] == expected_labels
        assert [source["dataKeys"][0]["name"] for source in datasources] == expected_keys
        assert [
            source["dataKeys"][0]["settings"]["lineSettings"]["lineType"]
            for source in datasources
        ] == [
            "dashed",
            "solid",
            "dashed",
            "solid",
            "dashed",
        ]


def test_bottom_guide_describes_every_corrected_line_family() -> None:
    """Keep the correction policy visible beside the charts that consume it."""

    payload = load_json_object(DASHBOARD_PATH)
    guide = dashboard_widget_by_id(payload, CORRECTION_GUIDE_WIDGET_ID)
    assert guide["typeFullFqn"] == "system.cards.html_card"
    assert guide["type"] == "static"
    assert guide["config"]["title"] == "Corrected GDD Line Descriptions"
    html = guide["config"]["settings"]["cardHtml"]
    for label in (
        "Block corrected air",
        "Block corrected soil",
        "Upslope air",
        "Downslope air",
        "Upslope soil",
        "Downslope soil",
        "Corrected ATMOS 41 / Weather Station",
        "KSTS reference",
    ):
        assert label in html


def test_block_dashboard_uses_daily_current_season_window_and_two_column_layout() -> None:
    """Keep cumulative comparisons on the same daily local-season contract as GDD."""

    payload = load_json_object(DASHBOARD_PATH)
    configuration = payload["configuration"]
    timewindow = configuration["timewindow"]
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
    layouts = configuration["states"]["default"]["layouts"]["main"]["widgets"]
    assert (layouts[OVERVIEW_WIDGET_ID]["row"], layouts[OVERVIEW_WIDGET_ID]["col"]) == (0, 0)
    assert (
        layouts[SOIL_OVERVIEW_WIDGET_ID]["row"],
        layouts[SOIL_OVERVIEW_WIDGET_ID]["col"],
    ) == (14, 0)
    assert [
        (
            layouts[stable_widget_id("block-gdd", block)]["row"],
            layouts[stable_widget_id("block-gdd", block)]["col"],
        )
        for block in ("B North", "F", "Ca-Cc", "P")
    ] == [(28, 0), (28, 12), (40, 0), (40, 12)]
    assert (
        layouts[CORRECTION_GUIDE_WIDGET_ID]["row"],
        layouts[CORRECTION_GUIDE_WIDGET_ID]["col"],
    ) == (52, 0)
    assert layouts[CORRECTION_GUIDE_WIDGET_ID]["sizeY"] == 7


def test_generated_charts_and_layouts_do_not_mutate_the_template() -> None:
    """Keep returned chart shells independent of source and sibling payloads."""

    from copy import deepcopy

    source = load_json_object(SOURCE_PATH)
    baseline = deepcopy(source)
    generated = build_block_gdd_dashboard(
        source, load_json_object(INVENTORY_PATH), load_json_object(MAPPING_PATH)
    )
    assert source == baseline
    widgets = generated["configuration"]["widgets"]
    widgets[OVERVIEW_WIDGET_ID]["config"]["datasources"][0]["dataKeys"][0]["label"] = "changed"
    assert (
        widgets[SOIL_OVERVIEW_WIDGET_ID]["config"]["datasources"][0]["dataKeys"][0]["label"]
        != "changed"
    )
    assert source == baseline
