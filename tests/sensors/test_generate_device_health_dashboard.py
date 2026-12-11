"""Tests for the device-health ThingsBoard dashboard generator."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

from sensors.dashboard.thingsboard import generate_device_health_dashboard as dashboard_command
from sensors.dashboard.thingsboard.thingsboard_device_health_generation import (
    generate_dashboard,
)


@pytest.fixture
def health_template() -> dict[str, Any]:
    """Return a chart export with nested visual defaults and one data key."""

    return {
        "configuration": {
            "settings": {"showEntitiesSelect": True},
            "widgets": {
                "template-widget": {
                    "config": {
                        "title": "Template",
                        "datasources": [
                            {
                                "deviceId": "template-device",
                                "name": "Template device",
                                "dataKeys": [
                                    {
                                        "name": "template_key",
                                        "label": "Template key",
                                        "_hash": "remove-me",
                                    }
                                ],
                            }
                        ],
                        "settings": {"legendConfig": {}, "yAxis": {}},
                    },
                }
            },
            "states": {
                "default": {
                    "name": "Template",
                    "layouts": {"main": {"widgets": {"template-widget": {}}}},
                }
            },
        }
    }


def test_generate_device_health_dashboard_uses_shared_data_key_builder(
    health_template: dict[str, Any],
) -> None:
    """Generate metric data keys with the shared ThingsBoard data-key contract."""
    template = health_template
    telemetry_inventory = {
        "devices": [
            {
                "id": "device-1",
                "name": "SE01-LS-1",
                "timeseries_keys": ["status_battery_level", "rssi"],
            }
        ]
    }

    generated = generate_dashboard(template, telemetry_inventory)

    widgets = list(generated["configuration"]["widgets"].values())
    battery_widget = next(
        widget for widget in widgets if widget["config"]["title"] == "Battery Level"
    )
    datasource = battery_widget["config"]["datasources"][0]
    data_key = datasource["dataKeys"][0]

    assert generated["title"] == "Device Health"
    assert generated["configuration"]["settings"]["showEntitiesSelect"] is False
    assert datasource["name"] == "SE01-LS-1"
    assert datasource["deviceId"] == "device-1"
    assert data_key["name"] == "status_battery_level"
    assert data_key["label"] == "SE01-LS-1"
    assert data_key["units"] == "%"
    assert data_key["decimals"] == 0
    assert "_hash" not in data_key


def test_device_health_dashboard_omits_devices_without_ihv_deployment(
    health_template: dict[str, Any],
) -> None:
    """Keep devices that the shared inventory policy excludes out of fleet health charts."""

    telemetry_inventory = {
        "devices": [
            {"id": "device-1", "name": "SE01-LS-1", "timeseries_keys": ["rssi"]},
            {"id": "device-2", "name": "EM300-DI", "timeseries_keys": ["rssi"]},
        ]
    }

    generated = generate_dashboard(health_template, telemetry_inventory)

    widgets = list(generated["configuration"]["widgets"].values())
    assert [widget["config"]["title"] for widget in widgets] == ["RSSI"]
    assert [source["name"] for source in widgets[0]["config"]["datasources"]] == ["SE01-LS-1"]


def test_device_health_command_reuses_generated_dashboard_cli(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Load both objects and create output parents through the shared command owner."""

    template_path = tmp_path / "template.json"
    inventory_path = tmp_path / "inventory.json"
    output_path = tmp_path / "generated" / "device-health.json"
    template_path.write_text('{"template": true}\n', encoding="utf-8")
    inventory_path.write_text('{"devices": ["sensor-1"]}\n', encoding="utf-8")
    calls: list[tuple[dict[str, object], dict[str, object]]] = []

    def generate(
        template: dict[str, object],
        telemetry_inventory: dict[str, object],
    ) -> dict[str, object]:
        """Record ordered inputs and return one generated payload."""

        calls.append((template, telemetry_inventory))
        return {"generated": True}

    monkeypatch.setitem(dashboard_command.main.keywords, "builder", generate)

    assert (
        dashboard_command.main(
            (
                "--template",
                str(template_path),
                "--telemetry-inventory",
                str(inventory_path),
                "--output",
                str(output_path),
            )
        )
        == 0
    )
    assert calls == [({"template": True}, {"devices": ["sensor-1"]})]
    assert output_path.read_text(encoding="utf-8") == '{\n  "generated": true\n}\n'


def test_device_health_metrics_keep_preference_order_colors_and_detached_templates(
    health_template: dict[str, Any],
) -> None:
    """Preserve the complete fleet chart contract with all metrics and color reuse."""

    keys = [
        "status_battery_level",
        "data_battery",
        "data_BAT",
        "data_BatV",
        "rssi",
        "snr",
        "status_margin",
        "f_cnt",
        "data_device_status",
    ]
    inventory = {
        "devices": [
            {"id": f"id-{i:02}", "name": f"Device {i:02}", "timeseries_keys": keys[:]}
            for i in reversed(range(13))
        ]
        + [{"name": "Invalid", "timeseries_keys": None}, "invalid"]
    }
    before = copy.deepcopy((health_template, inventory))

    generated = generate_dashboard(health_template, inventory)

    assert (health_template, inventory) == before
    widgets = list(generated["configuration"]["widgets"].values())
    assert [widget["config"]["title"] for widget in widgets] == [
        "Battery Level",
        "Battery Telemetry",
        "Battery Voltage",
        "RSSI",
        "SNR",
        "Link Margin",
        "Frame Counter",
        "Device Status",
    ]
    assert [
        widget["config"]["datasources"][0]["dataKeys"][0]["name"] for widget in widgets
    ] == [
        "status_battery_level",
        "data_BAT",
        "data_BatV",
        "rssi",
        "snr",
        "status_margin",
        "f_cnt",
        "data_device_status",
    ]
    for widget in widgets:
        sources = widget["config"]["datasources"]
        assert [source["deviceId"] for source in sources] == [f"id-{i:02}" for i in range(13)]
        assert sources[0]["dataKeys"][0]["color"] == sources[12]["dataKeys"][0]["color"]
        assert sources[0]["dataKeys"][0]["color"] != sources[1]["dataKeys"][0]["color"]
    widgets[0]["config"]["datasources"][0]["dataKeys"][0]["label"] = "changed"
    assert widgets[1]["config"]["datasources"][0]["dataKeys"][0]["label"] == "Device 00"
    assert (health_template, inventory) == before
