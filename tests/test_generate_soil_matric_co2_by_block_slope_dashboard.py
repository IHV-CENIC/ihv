"""Tests for the combined soil, matric, and CO2 dashboard generator."""

from __future__ import annotations

from pathlib import Path

from GIS.scripts.generate_soil_matric_co2_by_block_slope_dashboard import generate_dashboard
from dashboard.thingsboard import thingsboard_grouped_layout_defaults as layout_defaults
from dashboard.thingsboard import thingsboard_grouped_layout_exact as layout_exact
from dashboard.thingsboard import thingsboard_grouped_layout_order as layout_order
from dashboard.thingsboard import thingsboard_grouped_layout_source as layout_source
from dashboard.thingsboard.thingsboard_soil_dashboard_helpers import (
    label_without_block,
    member_blocks_for_widget_group,
    widget_group_for_block,
)
from dashboard.thingsboard.thingsboard_dashboard_templates import (
    first_datakey,
    first_datasource,
    first_layout_payload,
    first_widget_payload,
)
from dashboard.thingsboard.thingsboard_metric_dashboard_generation import (
    widget_id_for_group,
)


def test_grouped_layout_owners_keep_source_order_and_placements_separate() -> None:
    """Keep grouped-dashboard layout reuse on focused direct modules without a facade."""

    assert set(layout_source.__all__) == {
        "GROUPED_WIDGET_SIZE",
        "layout_cell_column",
        "layout_cell_position",
        "preferred_widget_size",
        "sorted_layout_cells",
        "title_to_layout_cells",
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
        "title_to_layout_cells",
    ):
        assert name not in layout_order.__dict__
    assert "default_layout_positions" not in layout_exact.__dict__
    assert "exact_layout_positions" not in layout_defaults.__dict__
    for owner in (layout_exact, layout_defaults):
        for name in ("ordered_group_keys", "preferred_widget_size", "title_to_layout_cells"):
            assert name not in owner.__dict__
    assert not Path("dashboard/thingsboard/thingsboard_grouped_layout_placement.py").exists()
    assert not Path("dashboard/thingsboard/thingsboard_grouped_layout_positions.py").exists()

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
    source_cells = layout_source.title_to_layout_cells(layout_dashboard)
    ordered_keys = layout_order.ordered_group_keys(
        mapping,
        grouped,
        layout_dashboard,
        group_by_slope=True,
    )

    assert layout_source.preferred_widget_size(layout_dashboard) == (8, 5)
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


def test_generate_dashboard_groups_sensors_by_metric_and_layout() -> None:
    """Group generated widgets by metric while preserving the template layout shell."""
    template = {
        "title": "Soil Sensors",
        "name": "Soil Sensors",
        "configuration": {
            "description": "",
            "widgets": {
                "template-widget": {
                    "sizeX": 8,
                    "sizeY": 5,
                    "config": {
                        "title": "Template",
                        "datasources": [
                            {
                                "deviceId": "template-device",
                                "name": "",
                                "dataKeys": [{"name": "data_water_SOIL", "label": "Template"}],
                            }
                        ],
                        "settings": {
                            "legendConfig": {},
                            "yAxis": {},
                        },
                    },
                }
            },
            "states": {
                "default": {
                    "name": "Soil Sensors",
                    "layouts": {"main": {"widgets": {"template-widget": {}}}},
                }
            },
            "settings": {"showEntitiesSelect": True},
        },
    }
    telemetry_inventory = {
        "devices": [
            {
                "id": "soil-up",
                "name": "SE01-LS-2",
                "timeseries_keys": ["data_water_SOIL"],
            },
            {
                "id": "matric-up",
                "name": "SDI-12-LS-US915-1",
                "timeseries_keys": ["matric_potential"],
            },
            {
                "id": "co2-up",
                "name": "EM500-CO2-915M-1",
                "timeseries_keys": ["data_co2"],
            },
            {
                "id": "soil-down",
                "name": "SE0X-LS-1",
                "timeseries_keys": ["data_water_SOIL1", "data_water_SOIL2"],
            },
            {
                "id": "co2-down",
                "name": "EM500-CO2-915M-8",
                "timeseries_keys": ["data_co2"],
            },
            {
                "id": "soil-ca",
                "name": "SE0X-LS-2",
                "timeseries_keys": ["data_water_SOIL1", "data_water_SOIL2"],
            },
            {
                "id": "co2-ca",
                "name": "EM500-CO2-915M-2",
                "timeseries_keys": ["data_co2"],
            },
            {
                "id": "soil-cc",
                "name": "SE01-LS-1",
                "timeseries_keys": ["data_water_SOIL"],
            },
            {
                "id": "co2-cc",
                "name": "EM500-CO2-915M-9",
                "timeseries_keys": ["data_co2"],
            },
            {
                "id": "matric-cc",
                "name": "SDI-12-LS-US915-2",
                "timeseries_keys": ["matric_potential"],
            },
        ]
    }
    mapping = {
        "by_block": {"P": {}, "Cc": {}, "I": {}},
        "by_device_name": {
            "SE01-LS-2": {"block": "P", "slope": "upslope", "label": "Soil Sensor - P"},
            "SDI-12-LS-US915-1": {
                "block": "P",
                "slope": "upslope",
                "label": "Soil Matric Sensor - P",
            },
            "EM500-CO2-915M-1": {
                "block": "P",
                "slope": "upslope",
                "label": "CO2 Sensor - P",
            },
            "SE0X-LS-1": {
                "block": "P",
                "slope": "downslope",
                "label": "Soil Sensor (Quad) - P",
            },
            "EM500-CO2-915M-8": {
                "block": "P",
                "slope": "downslope",
                "label": "CO2 Sensor - P",
            },
            "SE0X-LS-2": {
                "block": "Ca",
                "slope": "upslope",
                "label": "Soil Sensor (Quad) - Ca",
            },
            "EM500-CO2-915M-2": {
                "block": "Ca",
                "slope": "upslope",
                "label": "CO2 Sensor - Ca",
            },
            "SE01-LS-1": {
                "block": "Cc",
                "slope": "downslope",
                "label": "Soil Sensor - Cc",
            },
            "EM500-CO2-915M-9": {
                "block": "Cc",
                "slope": "downslope",
                "label": "CO2 Sensor - Cc",
            },
            "SDI-12-LS-US915-2": {
                "block": "Cc",
                "slope": "downslope",
                "label": "Soil Matric Sensor - Cc",
            },
        },
    }
    soil_layout_dashboard = {
        "configuration": {
            "widgets": {
                "widget-ca-cc-up": {"config": {"title": "Ca-Cc / upslope"}},
                "widget-ca-cc-down": {"config": {"title": "Ca-Cc / downslope"}},
                "widget-p-up": {"config": {"title": "P / upslope"}},
                "widget-p-down": {"config": {"title": "P / downslope"}},
            },
            "states": {
                "default": {
                    "layouts": {
                        "main": {
                            "widgets": {
                                "widget-ca-cc-up": {
                                    "sizeX": 14,
                                    "sizeY": 10,
                                    "mobileHeight": None,
                                    "row": 0,
                                    "col": 0,
                                },
                                "widget-ca-cc-down": {
                                    "sizeX": 14,
                                    "sizeY": 10,
                                    "mobileHeight": None,
                                    "row": 10,
                                    "col": 0,
                                },
                                "widget-p-up": {
                                    "sizeX": 14,
                                    "sizeY": 10,
                                    "mobileHeight": None,
                                    "row": 0,
                                    "col": 14,
                                },
                                "widget-p-down": {
                                    "sizeX": 14,
                                    "sizeY": 10,
                                    "mobileHeight": None,
                                    "row": 10,
                                    "col": 14,
                                },
                            }
                        }
                    }
                }
            },
        }
    }
    block_layout_dashboard = {
        "configuration": {
            "widgets": {
                "widget-ca-cc": {"config": {"title": "Ca-Cc"}},
                "widget-p": {"config": {"title": "P"}},
            },
            "states": {
                "default": {
                    "layouts": {
                        "main": {
                            "widgets": {
                                "widget-ca-cc": {
                                    "sizeX": 14,
                                    "sizeY": 10,
                                    "mobileHeight": None,
                                    "row": 0,
                                    "col": 14,
                                },
                                "widget-p": {
                                    "sizeX": 14,
                                    "sizeY": 10,
                                    "mobileHeight": None,
                                    "row": 10,
                                    "col": 14,
                                },
                            }
                        }
                    }
                }
            },
        }
    }

    for (
        metric,
        layout_dashboard,
        expected_title,
        expected_description,
        expected_titles,
        expected_positions,
        expected_datasources,
        expected_keys,
    ) in [
        (
            "soil",
            soil_layout_dashboard,
            "Soil Sensors by Block/Slope",
            "One soil sensor widget per vineyard block group and slope.",
            {
                "Ca-Cc / upslope",
                "Ca-Cc / downslope",
                "P / upslope",
                "P / downslope",
            },
            {
                "Ca-Cc / upslope": (0, 0),
                "Ca-Cc / downslope": (10, 0),
                "P / upslope": (0, 14),
                "P / downslope": (10, 14),
            },
            ["Soil Sensor (Quad)", "Soil Sensor"],
            ["data_water_SOIL1", "data_water_SOIL2", "data_water_SOIL"],
        ),
        (
            "matric",
            block_layout_dashboard,
            "Matric Sensors by Block",
            "One matric sensor widget per vineyard block group.",
            {"Ca-Cc", "P"},
            {"Ca-Cc": (0, 14), "P": (10, 14)},
            ["Soil Matric Sensor"],
            ["matric_potential"],
        ),
        (
            "co2",
            block_layout_dashboard,
            "CO2 by Block",
            "One CO2 widget per vineyard block group.",
            {"Ca-Cc", "P"},
            {"Ca-Cc": (0, 14), "P": (10, 14)},
            ["CO2 Sensor"],
            ["data_co2"],
        ),
    ]:
        generated = generate_dashboard(
            template,
            telemetry_inventory,
            mapping,
            layout_dashboard=layout_dashboard,
            metric_filter=metric,
        )
        widgets = list(generated["configuration"]["widgets"].values())

        assert generated["title"] == expected_title
        assert generated["name"] == expected_title
        assert generated["configuration"]["description"] == expected_description
        assert generated["configuration"]["settings"]["showEntitiesSelect"] is False
        assert generated["configuration"]["states"]["default"]["name"] == expected_title

        actual_titles = {widget["config"]["title"] for widget in widgets}
        assert actual_titles == expected_titles

        for widget in widgets:
            ds_names = [ds["name"] for ds in widget["config"]["datasources"]]
            for name in ds_names:
                assert name in expected_datasources
            for ds in widget["config"]["datasources"]:
                for key in ds["dataKeys"]:
                    assert key["name"] in expected_keys
                    if (
                        key["name"].startswith("data_water_SOIL")
                        and key["name"] != "data_water_SOIL"
                    ):
                        assert "Depth" not in key["label"]
                        assert "Lateral position" in key["label"]

        layout = generated["configuration"]["states"]["default"]["layouts"]["main"]["widgets"]
        for widget in widgets:
            title = widget["config"]["title"]
            if " / " in title:
                block, slope = title.split(" / ")
                widget_id = widget_id_for_group(block, slope)
            else:
                widget_id = widget_id_for_group(title)
            assert widget_id in layout
            cell = layout[widget_id]
            assert cell["sizeX"] == 14
            assert cell["sizeY"] == 10
            assert (cell["row"], cell["col"]) == expected_positions[title]

        if metric == "matric":
            cc_widget = next(
                widget for widget in widgets if widget["config"]["title"] == "Ca-Cc"
            )
            assert [
                datasource["deviceId"] for datasource in cc_widget["config"]["datasources"]
            ] == ["matric-cc"]
