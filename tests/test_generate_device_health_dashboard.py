"""Tests for the device-health ThingsBoard dashboard generator."""

from __future__ import annotations

from dashboard.thingsboard.thingsboard_device_health_generation import generate_dashboard


def test_generate_device_health_dashboard_uses_shared_data_key_builder() -> None:
    """Generate metric data keys with the shared ThingsBoard data-key contract."""
    template = {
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
