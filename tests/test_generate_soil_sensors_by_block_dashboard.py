"""Tests for the soil-sensor dashboard generator script."""

from __future__ import annotations

from importlib.util import find_spec

from GIS.scripts.generate_soil_sensors_by_block_dashboard import generate_dashboard
from dashboard.thingsboard import thingsboard_soil_block_entry_contract as entry_contract
from dashboard.thingsboard import thingsboard_soil_block_entry_discovery as entry_discovery
from dashboard.thingsboard import thingsboard_soil_block_quad_entries as quad_entries
from dashboard.thingsboard.thingsboard_soil_block_dashboard_generation import (
    widget_id_for_block,
)


def test_generate_dashboard_preserves_layout_and_adds_quad_sensors() -> None:
    """Keep the template layout while expanding the soil-sensor widgets per block."""
    template = {
        "title": "Soil Sensors",
        "name": "Soil Sensors",
        "configuration": {
            "description": "",
            "widgets": {
                "widget-1": {
                    "sizeX": 8,
                    "sizeY": 5,
                    "config": {
                        "title": "SE01-LS-1",
                        "datasources": [
                            {
                                "deviceId": "device-1",
                                "name": "",
                                "dataKeys": [
                                    {
                                        "name": "data_water_SOIL",
                                        "label": "% Soil Moisture",
                                    },
                                    {
                                        "name": "data_temp_SOIL",
                                        "label": "Soil Temperature",
                                    },
                                    {
                                        "name": "data_conduct_SOIL",
                                        "label": "Soil Conductivity",
                                    },
                                ],
                            }
                        ],
                    },
                },
                "widget-2": {
                    "sizeX": 8,
                    "sizeY": 5,
                    "config": {
                        "title": "TEROS 22 - 1",
                        "datasources": [
                            {
                                "deviceId": "device-2",
                                "name": "",
                                "dataKeys": [
                                    {
                                        "name": "matric_potential",
                                        "label": "Matric Potential",
                                    }
                                ],
                            }
                        ],
                    },
                },
                "widget-3": {
                    "sizeX": 8,
                    "sizeY": 5,
                    "config": {
                        "title": "SE01-LS-2",
                        "datasources": [
                            {
                                "deviceId": "device-3",
                                "name": "",
                                "dataKeys": [
                                    {
                                        "name": "data_water_SOIL",
                                        "label": "% Soil Moisture",
                                    },
                                    {
                                        "name": "data_temp_SOIL",
                                        "label": "Soil Temperature",
                                    },
                                    {
                                        "name": "data_conduct_SOIL",
                                        "label": "Soil Conductivity",
                                    },
                                ],
                            }
                        ],
                    },
                },
            },
            "states": {
                "default": {
                    "name": "Soil Sensors",
                    "layouts": {
                        "main": {
                            "widgets": {
                                "widget-1": {},
                                "widget-2": {},
                                "widget-3": {},
                            }
                        }
                    },
                }
            },
        },
    }
    telemetry_inventory = {
        "devices": [
            {
                "id": "device-1",
                "name": "SE01-LS-1",
                "timeseries_keys": [
                    "data_water_SOIL",
                    "data_temp_SOIL",
                    "data_conduct_SOIL",
                ],
            },
            {
                "id": "device-2",
                "name": "SDI-12-LS-US915-1",
                "timeseries_keys": ["matric_potential"],
            },
            {
                "id": "device-3",
                "name": "SE01-LS-2",
                "timeseries_keys": [
                    "data_water_SOIL",
                    "data_temp_SOIL",
                    "data_conduct_SOIL",
                ],
            },
            {
                "id": "device-4",
                "name": "SE0X-LS-1",
                "timeseries_keys": [
                    "data_water_SOIL1",
                    "data_temp_SOIL1",
                    "data_conduct_SOIL1",
                    "data_water_SOIL2",
                    "data_temp_SOIL2",
                    "data_conduct_SOIL2",
                    "data_water_SOIL3",
                    "data_temp_SOIL3",
                    "data_conduct_SOIL3",
                    "data_water_SOIL4",
                    "data_temp_SOIL4",
                    "data_conduct_SOIL4",
                ],
            },
            {
                "id": "device-5",
                "name": "SE0X-LS-2",
                "timeseries_keys": [
                    "data_water_SOIL1",
                    "data_temp_SOIL1",
                    "data_conduct_SOIL1",
                    "data_water_SOIL2",
                    "data_temp_SOIL2",
                    "data_conduct_SOIL2",
                    "data_water_SOIL3",
                    "data_temp_SOIL3",
                    "data_conduct_SOIL3",
                    "data_water_SOIL4",
                    "data_temp_SOIL4",
                    "data_conduct_SOIL4",
                ],
            },
        ]
    }
    mapping = {
        "by_block": {"P": {}, "Cc": {}, "Ca": {}},
        "by_device_name": {
            "SE01-LS-1": {"block": "Cc", "label": "Soil Sensor - Cc"},
            "SDI-12-LS-US915-1": {
                "block": "P",
                "label": "Soil Matric Sensor - P",
            },
            "SE01-LS-2": {"block": "P", "label": "Soil Sensor - P"},
            "SE0X-LS-1": {"block": "P", "label": "Soil Sensor (Quad) - P"},
            "SE0X-LS-2": {"block": "Ca", "label": "Soil Sensor (Quad) - Ca"},
        },
    }
    existing_dashboard = {
        "configuration": {
            "widgets": {
                widget_id_for_block("P"): {"sizeX": 14, "sizeY": 10},
                widget_id_for_block("Cc"): {"sizeX": 14, "sizeY": 10},
            },
            "states": {
                "default": {
                    "layouts": {
                        "main": {
                            "widgets": {
                                widget_id_for_block("P"): {
                                    "sizeX": 14,
                                    "sizeY": 10,
                                    "mobileHeight": None,
                                    "row": 0,
                                    "col": 14,
                                },
                                widget_id_for_block("Cc"): {
                                    "sizeX": 14,
                                    "sizeY": 10,
                                    "mobileHeight": None,
                                    "row": 0,
                                    "col": 0,
                                },
                            },
                            "gridSettings": {"layoutType": "default"},
                        }
                    }
                }
            },
        }
    }

    generated = generate_dashboard(
        template,
        telemetry_inventory,
        mapping,
        existing_dashboard=existing_dashboard,
    )

    assert generated["title"] == "Soil Sensors by Block"
    assert generated["name"] == "Soil Sensors by Block"
    widgets = list(generated["configuration"]["widgets"].values())
    assert [widget["config"]["title"] for widget in widgets] == ["P", "Ca-Cc"]

    p_widget = widgets[0]
    assert [item["name"] for item in p_widget["config"]["datasources"]] == [
        "Soil Sensor",
        "Soil Sensor (Quad)",
    ]
    assert [
        data_key["name"] for data_key in p_widget["config"]["datasources"][0]["dataKeys"]
    ] == [
        "data_water_SOIL",
        "data_temp_SOIL",
        "data_conduct_SOIL",
    ]
    assert [
        data_key["name"] for data_key in p_widget["config"]["datasources"][1]["dataKeys"]
    ] == [
        "data_water_SOIL1",
        "data_temp_SOIL1",
        "data_conduct_SOIL1",
        "data_water_SOIL2",
        "data_temp_SOIL2",
        "data_conduct_SOIL2",
        "data_water_SOIL3",
        "data_temp_SOIL3",
        "data_conduct_SOIL3",
        "data_water_SOIL4",
        "data_temp_SOIL4",
        "data_conduct_SOIL4",
    ]
    assert p_widget["config"]["datasources"][1]["dataKeys"][0]["label"] == (
        "Soil Sensor (Quad): Sensor 1 % Soil Moisture"
    )
    assert p_widget["config"]["datasources"][1]["dataKeys"][-1]["label"] == (
        "Soil Sensor (Quad): Sensor 4 Soil Conductivity"
    )

    ca_cc_widget = widgets[1]
    assert [item["name"] for item in ca_cc_widget["config"]["datasources"]] == [
        "Soil Sensor",
        "Soil Sensor (Quad)",
    ]

    layout = generated["configuration"]["states"]["default"]["layouts"]["main"]["widgets"]
    assert generated["configuration"]["states"]["default"]["layouts"]["main"][
        "gridSettings"
    ] == {"layoutType": "default"}
    assert layout[widget_id_for_block("P")] == {
        "sizeX": 14,
        "sizeY": 10,
        "mobileHeight": None,
        "row": 0,
        "col": 14,
    }
    assert layout[widget_id_for_block("Ca-Cc")] == {
        "sizeX": 14,
        "sizeY": 10,
        "mobileHeight": None,
        "row": 0,
        "col": 0,
    }
    assert widget_id_for_block("Cc") not in layout
    assert widget_id_for_block("Ca") not in layout


def test_soil_dashboard_entries_have_direct_contract_and_policy_owners() -> None:
    """Keep the shared entry record separate from discovery and quad policy."""
    assert entry_contract.__all__ == ["WidgetEntry"]
    assert "WidgetEntry" not in entry_discovery.__dict__
    assert "WidgetEntry" not in quad_entries.__dict__
    assert find_spec("dashboard.thingsboard.thingsboard_soil_block_entries") is None
