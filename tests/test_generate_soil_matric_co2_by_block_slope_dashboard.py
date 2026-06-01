"""Tests for the combined soil, matric, and CO2 dashboard generator."""

from __future__ import annotations

import runpy
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "scripts" / "generate_soil_matric_co2_by_block_slope_dashboard.py")
)
DEVICE_HEALTH_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "scripts" / "generate_device_health_dashboard.py")
)
SOIL_SENSORS_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "scripts" / "generate_soil_sensors_by_block_dashboard.py")
)

first_datakey = SCRIPT_GLOBALS["first_datakey"]
first_datasource = SCRIPT_GLOBALS["first_datasource"]
first_layout_payload = SCRIPT_GLOBALS["first_layout_payload"]
first_widget_payload = SCRIPT_GLOBALS["first_widget_payload"]
generate_dashboard = SCRIPT_GLOBALS["generate_dashboard"]
health_first_datakey = DEVICE_HEALTH_GLOBALS["first_datakey"]
health_first_datasource = DEVICE_HEALTH_GLOBALS["first_datasource"]
health_first_layout_payload = DEVICE_HEALTH_GLOBALS["first_layout_payload"]
health_first_widget_payload = DEVICE_HEALTH_GLOBALS["first_widget_payload"]
soil_label_without_block = SOIL_SENSORS_GLOBALS["label_without_block"]
soil_member_blocks_for_widget_group = SOIL_SENSORS_GLOBALS[
    "member_blocks_for_widget_group"
]
soil_widget_group_for_block = SOIL_SENSORS_GLOBALS["widget_group_for_block"]
widget_group_for_block = SCRIPT_GLOBALS["widget_group_for_block"]
label_without_group_block = SCRIPT_GLOBALS["label_without_block"]
widget_id_for_group = SCRIPT_GLOBALS["widget_id_for_group"]


def test_shared_dashboard_template_helpers_keep_generators_aligned() -> None:
    """Keep both dashboard generators on one template-extraction contract."""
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
            "default": {
                "layouts": {"main": {"widgets": {"widget-a": {"row": 0, "col": 0}}}}
            }
        },
    }

    widget_id, widget = first_widget_payload(configuration)
    health_widget_id, health_widget = health_first_widget_payload(configuration)
    assert (widget_id, widget) == (health_widget_id, health_widget)

    layout = first_layout_payload(configuration, widget_id)
    health_layout = health_first_layout_payload(configuration, health_widget_id)
    assert layout == health_layout

    datasource = first_datasource(widget)
    health_datasource = health_first_datasource(health_widget)
    assert datasource == health_datasource

    assert first_datakey(datasource) == health_first_datakey(health_datasource)


def test_shared_soil_widget_group_helpers_keep_generators_aligned() -> None:
    """Keep the soil dashboard generators on one block-grouping helper contract."""
    assert widget_group_for_block("Ca") == "Ca-Cc"
    assert widget_group_for_block("P") == "P"
    assert widget_group_for_block("Ca") == soil_widget_group_for_block("Ca")
    assert widget_group_for_block("Cc") == soil_widget_group_for_block("Cc")
    assert label_without_group_block("Soil Sensor - Ca", "Ca") == (
        soil_label_without_block("Soil Sensor - Ca", "Ca")
    )
    assert (
        soil_label_without_block(
            "Loose Sensor",
            "UNASSIGNED",
            preserve_unassigned=True,
        )
        == "Loose Sensor"
    )
    assert soil_member_blocks_for_widget_group("Ca-Cc") == ("Cc", "Ca")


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
                "id": "weather",
                "name": "SDI-12-LS-US915-2",
                "timeseries_keys": ["matric_potential"],
            },
        ]
    }
    mapping = {
        "by_block": {"P": {}, "I": {}},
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
            "SDI-12-LS-US915-2": {"block": "I", "slope": None, "label": "Weather Station - I"},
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
            {"P"},
            {"P": (10, 14)},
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
