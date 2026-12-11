"""Grouped ThingsBoard dashboard layout and shared template-helper regressions."""

from __future__ import annotations

from sensors.dashboard.thingsboard import thingsboard_dashboard_helpers as dashboard_readers
from sensors.dashboard.thingsboard.thingsboard_grouped_layout import (
    GROUPED_WIDGET_SIZE,
    grouped_layout_positions,
)
from sensors.thingsboard.thingsboard_block_groups import (
    label_without_block,
    member_blocks_for_widget_group,
    widget_group_for_block,
)
from sensors.dashboard.thingsboard.thingsboard_template_payloads import (
    first_datakey,
    first_datasource,
    first_layout_payload,
    first_widget_payload,
)


def test_grouped_layout_keeps_existing_cells_in_source_order() -> None:
    """Keep each slope widget at its existing cell and order groups by that layout."""

    layout_dashboard = {
        "configuration": {
            "widgets": {
                "b-up": {"config": {"title": "B / upslope"}},
                "b-down": {"config": {"title": "B / downslope"}},
                "p-up": {"config": {"title": "P / upslope"}},
            },
            "states": {
                "default": {
                    "layouts": {
                        "main": {
                            "widgets": {
                                "b-up": {"row": 0, "col": 0, "sizeX": 8, "sizeY": 5},
                                "b-down": {"row": 5, "col": 0},
                                "p-up": {"row": 0, "col": 8},
                            }
                        }
                    }
                }
            },
        }
    }
    grouped = {
        ("P", "upslope"): [],
        ("B", "downslope"): [],
        ("B", "upslope"): [],
    }
    mapping = {"by_block": {"P": {}, "B": {}}}
    source = dashboard_readers.dashboard_layout_source(
        layout_dashboard,
        default_size=GROUPED_WIDGET_SIZE,
    )

    ordered_keys, positions = grouped_layout_positions(
        mapping,
        grouped,
        source.layout_cells_by_title,
        group_by_slope=True,
        widget_size=source.widget_size,
    )

    assert source.widget_size == (8, 5)
    assert ordered_keys == [
        ("B", "upslope"),
        ("B", "downslope"),
        ("P", "upslope"),
    ]
    assert positions == {
        ("B", "upslope"): (0, 0),
        ("B", "downslope"): (5, 0),
        ("P", "upslope"): (0, 8),
    }


def test_grouped_layout_stacks_unplaced_groups_below_the_existing_column() -> None:
    """Place groups without an existing cell below the placed widgets of the reused column."""

    ordered_keys, positions = grouped_layout_positions(
        {"by_block": {"B": {}, "P": {}, "F": {}}},
        {"B": [], "P": [], "F": []},
        {"B": {"row": 0, "col": 14}},
        group_by_slope=False,
        widget_size=(14, 10),
    )

    assert ordered_keys == ["B", "P", "F"]
    assert positions == {"B": (0, 14), "P": (10, 14), "F": (20, 14)}


def test_shared_dashboard_template_helpers_keep_generators_aligned() -> None:
    """Keep dashboard generators on one template-extraction helper contract."""

    configuration = {
        "widgets": {
            "widget-a": {
                "config": {
                    "datasources": [
                        {
                            "deviceId": "device-a",
                            "dataKeys": [{"name": "data_water_SOIL", "label": "Soil"}],
                        }
                    ]
                }
            }
        },
        "states": {
            "default": {"layouts": {"main": {"widgets": {"widget-a": {"row": 0, "col": 0}}}}}
        },
    }

    widget_id, widget = first_widget_payload(configuration)

    layout = first_layout_payload(configuration, widget_id)
    datasource = first_datasource(widget)
    assert first_datakey(datasource) == {"name": "data_water_SOIL", "label": "Soil"}
    assert layout == {"row": 0, "col": 0}


def test_shared_soil_widget_group_helpers_keep_generators_aligned() -> None:
    """Keep the soil dashboard generators on one block-grouping helper contract."""

    assert widget_group_for_block("Ca") == "Ca-Cc"
    assert widget_group_for_block("P") == "P"
    assert widget_group_for_block("Cc") == "Ca-Cc"
    assert label_without_block("Soil Sensor - Ca", "Ca") == "Soil Sensor"
    assert (
        label_without_block(
            "Loose Sensor",
            "UNASSIGNED",
            preserve_unassigned=True,
        )
        == "Loose Sensor"
    )
    assert member_blocks_for_widget_group("Ca-Cc") == ("Cc", "Ca")
