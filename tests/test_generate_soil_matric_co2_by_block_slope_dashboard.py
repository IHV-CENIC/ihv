from __future__ import annotations

import runpy
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "tmp" / "generate_soil_matric_co2_by_block_slope_dashboard.py")
)

generate_dashboard = SCRIPT_GLOBALS["generate_dashboard"]
widget_id_for_group_slope = SCRIPT_GLOBALS["widget_id_for_group_slope"]


def test_generate_dashboard_groups_sensors_by_block_group_and_slope() -> None:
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
    layout_dashboard = {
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

    for metric, expected_datasources, expected_keys in [
        ("soil", ["Soil Sensor (Quad)", "Soil Sensor"], ["data_water_SOIL1", "data_water_SOIL2", "data_water_SOIL"]),
        ("matric", ["Soil Matric Sensor"], ["matric_potential"]),
        ("co2", ["CO2 Sensor"], ["data_co2"]),
    ]:
        generated = generate_dashboard(
            template,
            telemetry_inventory,
            mapping,
            layout_dashboard=layout_dashboard,
            metric_filter=metric,
        )
        widgets = list(generated["configuration"]["widgets"].values())
        actual_titles = [widget["config"]["title"] for widget in widgets]
        # Build expected titles for present blocks/slopes in this metric
        present_blocks = set()
        for widget in widgets:
            title = widget["config"]["title"]
            block = title.split(" / ")[0]
            present_blocks.add(block)
        expected_titles = []
        for block in sorted(present_blocks):
            for slope in ["upslope", "downslope"]:
                t = f"{block} / {slope}"
                if t in actual_titles:
                    expected_titles.append(t)
        assert actual_titles == expected_titles
        # All datasources in all widgets should match the expected for this metric
        for widget in widgets:
            ds_names = [ds["name"] for ds in widget["config"]["datasources"]]
            for name in ds_names:
                assert name in expected_datasources
            for ds in widget["config"]["datasources"]:
                for key in ds["dataKeys"]:
                    assert key["name"] in expected_keys
        # Layout is preserved for present widgets
        layout = generated["configuration"]["states"]["default"]["layouts"]["main"]["widgets"]
        for widget in widgets:
            title = widget["config"]["title"]
            block, slope = title.split(" / ")
            widget_id = widget_id_for_group_slope(block, slope)
            assert widget_id in layout
            cell = layout[widget_id]
            assert cell["sizeX"] == 14
            assert cell["sizeY"] == 10
            assert cell["col"] == 14
