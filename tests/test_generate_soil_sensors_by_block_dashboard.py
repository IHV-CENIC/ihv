"""Tests for the soil-sensor dashboard generator script."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path

import pytest
from GIS.scripts import generate_soil_sensors_by_block_dashboard as dashboard_command
from GIS.scripts.generate_soil_sensors_by_block_dashboard import (
    DEFAULT_MAPPING,
    DEFAULT_OUTPUT,
    DEFAULT_TELEMETRY,
    DEFAULT_TEMPLATE,
    generate_dashboard,
)
from dashboard.thingsboard import thingsboard_soil_block_dashboard_existing as existing_owner
from dashboard.thingsboard import thingsboard_soil_block_dashboard_layout as layout_owner
from dashboard.thingsboard import thingsboard_soil_block_dashboard_widgets as widget_owner
from dashboard.thingsboard import thingsboard_soil_block_entry_contract as entry_contract
from dashboard.thingsboard import thingsboard_soil_block_entry_discovery as entry_discovery
from dashboard.thingsboard import thingsboard_soil_block_quad_entries as quad_entries
from dashboard.thingsboard.thingsboard_soil_block_dashboard_widgets import (
    widget_id_for_block,
)
from scripts.json_helpers import load_json_object


def test_soil_dashboard_command_reuses_generated_cli_lifecycle(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retain existing-layout policy while sharing the complete JSON command lifecycle."""

    template = tmp_path / "template.json"
    inventory = tmp_path / "inventory.json"
    mapping = tmp_path / "mapping.json"
    existing = tmp_path / "existing.json"
    output = tmp_path / "generated" / "soil.json"
    template.write_text('{"template": true}\n', encoding="utf-8")
    inventory.write_text('{"devices": ["sensor-1"]}\n', encoding="utf-8")
    mapping.write_text('{"sensor-1": "F"}\n', encoding="utf-8")
    existing.write_text('{"layout": "preserved"}\n', encoding="utf-8")
    calls: list[tuple[dict[str, object], ...]] = []

    def generate(
        template_payload: dict[str, object],
        inventory_payload: dict[str, object],
        mapping_payload: dict[str, object],
        *,
        existing_dashboard: dict[str, object] | None,
    ) -> dict[str, object]:
        calls.append(
            (template_payload, inventory_payload, mapping_payload, existing_dashboard or {})
        )
        return {"generated": True}

    monkeypatch.setattr(dashboard_command, "generate_dashboard", generate)

    assert (
        dashboard_command.main(
            (
                "--template",
                str(template),
                "--telemetry-inventory",
                str(inventory),
                "--mapping",
                str(mapping),
                "--existing-dashboard",
                str(existing),
                "--output",
                str(output),
            )
        )
        == 0
    )
    assert calls == [
        (
            {"template": True},
            {"devices": ["sensor-1"]},
            {"sensor-1": "F"},
            {"layout": "preserved"},
        )
    ]
    assert output.read_text(encoding="utf-8") == '{\n  "generated": true\n}\n'


def test_soil_dashboard_command_defaults_to_output_as_existing_layout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the tracked output as both the default destination and saved-layout source."""

    template = tmp_path / "template.json"
    inventory = tmp_path / "inventory.json"
    mapping = tmp_path / "mapping.json"
    output = tmp_path / "generated" / "soil.json"
    template.write_text('{"template": true}\n', encoding="utf-8")
    inventory.write_text('{"devices": []}\n', encoding="utf-8")
    mapping.write_text("{}\n", encoding="utf-8")
    output.parent.mkdir()
    output.write_text('{"layout": "saved"}\n', encoding="utf-8")
    seen: list[dict[str, object] | None] = []

    def generate(*_payloads, existing_dashboard=None):
        seen.append(existing_dashboard)
        return {"generated": True}

    monkeypatch.setattr(dashboard_command, "DEFAULT_OUTPUT", output)
    monkeypatch.setattr(dashboard_command, "generate_dashboard", generate)

    assert (
        dashboard_command.main(
            (
                "--template",
                str(template),
                "--telemetry-inventory",
                str(inventory),
                "--mapping",
                str(mapping),
            )
        )
        == 0
    )
    assert seen == [{"layout": "saved"}]
    assert output.read_text(encoding="utf-8") == '{\n  "generated": true\n}\n'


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


def test_soil_dashboard_layout_uses_direct_existing_and_widget_owners() -> None:
    """Keep reconciliation and widget construction off the layout composition surface."""

    assert existing_owner.__all__ == [
        "ExistingDashboardMaps",
        "existing_dashboard_maps",
        "existing_widget_id_for_group",
        "preferred_widget_size",
        "preserve_existing_layout_settings",
    ]
    assert widget_owner.__all__ == [
        "configured_widget",
        "merged_datasources",
        "widget_id_for_block",
    ]
    assert layout_owner.__all__ == ["GeneratedWidgetMaps", "generated_widget_maps"]
    for moved_name in (*existing_owner.__all__, *widget_owner.__all__):
        assert not hasattr(layout_owner, moved_name)
    assert (
        find_spec("dashboard.thingsboard.thingsboard_soil_block_dashboard_generation") is None
    )


def test_tracked_soil_dashboard_matches_deployment_neutral_generation() -> None:
    """Keep generated content aligned while excluding live ThingsBoard identity metadata."""

    tracked = load_json_object(DEFAULT_OUTPUT)
    generated = generate_dashboard(
        load_json_object(DEFAULT_TEMPLATE),
        load_json_object(DEFAULT_TELEMETRY),
        load_json_object(DEFAULT_MAPPING),
        existing_dashboard=tracked,
    )

    assert generated == {key: tracked[key] for key in generated}
    assert set(tracked) - set(generated) == {
        "assignedCustomers",
        "createdTime",
        "externalId",
        "id",
        "tenantId",
        "version",
    }
