"""Direct grouped ThingsBoard dashboard helper-owner regressions."""

from __future__ import annotations

from pathlib import Path

from sensors.dashboard.thingsboard import thingsboard_dashboard_helpers as dashboard_readers
from sensors.thingsboard import thingsboard_grouped_layout_defaults as layout_defaults
from sensors.thingsboard import thingsboard_grouped_layout_exact as layout_exact
from sensors.thingsboard import thingsboard_grouped_layout_order as layout_order
from sensors.thingsboard import thingsboard_grouped_layout_source as layout_source
from sensors.dashboard.thingsboard.thingsboard_soil_dashboard_helpers import (
    label_without_block,
    member_blocks_for_widget_group,
    widget_group_for_block,
)
from sensors.thingsboard.thingsboard_template_payloads import (
    first_datakey,
    first_datasource,
    first_layout_payload,
    first_widget_payload,
)


def test_grouped_layout_owners_keep_source_order_and_placements_separate() -> None:
    """Keep grouped-dashboard layout reuse on focused direct modules without a facade."""

    assert set(layout_source.__all__) == {
        "GROUPED_WIDGET_SIZE",
        "layout_cell_column",
        "layout_cell_position",
        "sorted_layout_cells",
    }
    assert layout_order.__all__ == ["SLOPE_ORDER", "ordered_group_keys"]
    assert layout_exact.__all__ == ["exact_layout_positions"]
    assert layout_defaults.__all__ == ["default_layout_positions"]
    for name in (
        "default_layout_positions",
        "exact_layout_positions",
        "ordered_group_keys",
    ):
        assert name not in layout_source.__dict__
    for name in (
        "default_layout_positions",
        "exact_layout_positions",
        "dashboard_layout_source",
    ):
        assert name not in layout_order.__dict__
    assert "default_layout_positions" not in layout_exact.__dict__
    assert "exact_layout_positions" not in layout_defaults.__dict__
    for owner in (layout_exact, layout_defaults):
        for name in ("dashboard_layout_source", "ordered_group_keys"):
            assert name not in owner.__dict__
    assert not Path("sensors/thingsboard/thingsboard_grouped_layout_placement.py").exists()
    assert not Path("sensors/thingsboard/thingsboard_grouped_layout_positions.py").exists()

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
        default_size=layout_source.GROUPED_WIDGET_SIZE,
    )
    source_cells = source.layout_cells_by_title
    ordered_keys = layout_order.ordered_group_keys(
        mapping,
        grouped,
        source_cells,
        group_by_slope=True,
    )

    assert source.widget_size == (8, 5)
    assert ordered_keys == [
        ("B", "upslope"),
        ("B", "downslope"),
        ("P", "upslope"),
    ]
    assert layout_exact.exact_layout_positions(
        ordered_keys,
        source_cells,
        group_by_slope=True,
    ) == {
        ("B", "upslope"): (0, 0),
        ("B", "downslope"): (5, 0),
        ("P", "upslope"): (0, 8),
    }
    assert layout_defaults.default_layout_positions(
        {"by_block": {"B": {}, "P": {}, "F": {}}},
        {"B": [], "P": [], "F": []},
        {"B": {"row": 0, "col": 14}},
        ["B", "P", "F"],
        group_by_slope=False,
        widget_size=(14, 10),
        occupied_positions={"B": (0, 14)},
    ) == {"P": (10, 14), "F": (20, 14)}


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
