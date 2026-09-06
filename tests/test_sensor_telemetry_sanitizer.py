"""Regression coverage for documented sensor-error sanitization."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from dashboard.thingsboard import sensor_telemetry_sanitizer_rule_chain as rule_chain_owner
from dashboard.thingsboard import sync_sensor_telemetry_sanitizer as command_owner
from dashboard.thingsboard.sensor_telemetry_sanitizer_rule_chain import (
    RULE_CHAIN_INPUT_NODE_TYPE,
    SANITIZER_NODE_NAME,
    sanitizer_metadata_update,
)


SCRIPT_PATH = Path("dashboard/thingsboard/sensor_telemetry_sanitizer.js")


def run_sanitizer(*, message: dict[str, object], device_name: str) -> dict[str, object]:
    """Execute the checked-in ThingsBoard JavaScript through Node."""

    runner = "\n".join(
        (
            SCRIPT_PATH.read_text(encoding="utf-8").replace(
                "return sanitizeSensorTelemetry(msg, metadata, msgType);", ""
            ),
            "const input = JSON.parse(process.argv[1]);",
            "console.log(JSON.stringify(sanitizeSensorTelemetry("
            "input.msg, input.metadata, input.msgType)));",
        )
    )
    result = subprocess.run(
        [
            "node",
            "--input-type=commonjs",
            "--eval",
            runner,
            json.dumps(
                {
                    "msg": message,
                    "metadata": {"deviceName": device_name},
                    "msgType": "POST_TELEMETRY_REQUEST",
                }
            ),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)
    assert isinstance(payload, dict)
    return payload


def test_dragino_ds18b20_unavailable_sentinel_is_not_saved_as_temperature() -> None:
    """Drop the DS18B20 unavailable sentinel and report the sensor as unavailable."""

    result = run_sanitizer(
        message={"data_temp_DS18B20": 327.6, "data_temp_SOIL": 24.7},
        device_name="SE01-LS-1",
    )
    assert result["msg"] == {
        "data_temp_SOIL": 24.7,
        "externalTemperatureSensorAvailable": False,
        "soilProbeAvailable": True,
    }


def test_dragino_keeps_valid_temperature_and_filters_missing_soil_probe() -> None:
    """Keep a real temperature and drop the soil readings when the probe is absent."""

    result = run_sanitizer(
        message={
            "data_temp_DS18B20": 20.2,
            "data_s_flag": 0,
            "data_water_SOIL1": 15.4,
            "data_temp_SOIL1": 23.1,
            "data_conduct_SOIL1": 54,
        },
        device_name="SE0X-LS-1",
    )
    assert result["msg"] == {
        "data_temp_DS18B20": 20.2,
        "data_s_flag": 0,
        "externalTemperatureSensorAvailable": True,
        "soilProbeAvailable": False,
    }


def test_dragino_uses_decoder_availability_without_saving_a_duplicate_key() -> None:
    """Use the decoder's own availability flag without saving a second copy of it."""

    result = run_sanitizer(
        message={"data_externalTemperatureSensorAvailable": False},
        device_name="SE01-LS-1",
    )

    assert result["msg"] == {"externalTemperatureSensorAvailable": False}


def test_documented_teros_and_milesight_sentinels_are_not_saved() -> None:
    """Drop the documented TEROS and Milesight sentinels and report each as unavailable."""

    teros = run_sanitizer(
        message={"matric_potential": -9999, "temp": -9992},
        device_name="SDI-12-LS-US915-2",
    )
    assert teros["msg"] == {"teros22MeasurementAvailable": False}

    co2 = run_sanitizer(
        message={
            "data_co2": 65535,
            "data_pressure": 6553.5,
            "data_temperature": -0.1,
            "data_humidity": 127.5,
        },
        device_name="EM500-CO2-915M-1",
    )
    assert co2["msg"] == {"em500Co2MeasurementAvailable": False}

    pressure = run_sanitizer(
        message={"data_pressure": 65533},
        device_name="EM500-PP-4842",
    )
    assert pressure["msg"] == {"em500PressureMeasurementAvailable": False}


def test_unrelated_telemetry_is_untouched() -> None:
    """Leave a device outside the sanitizer's device list unchanged."""

    result = run_sanitizer(
        message={"data_temp_DS18B20": 327.6},
        device_name="Apogee SU-221 UV",
    )
    assert result["msg"] == {"data_temp_DS18B20": 327.6}


def test_rule_chain_update_replaces_only_the_direct_telemetry_save_path() -> None:
    """Insert the sanitizer on the direct save path and leave the other branches alone."""

    metadata = {
        "ruleChainId": {"entityType": "RULE_CHAIN", "id": "root"},
        "nodes": [
            {"name": "Save Timeseries", "type": "save", "configuration": {}},
            {"name": "Message Type Switch", "type": "switch", "configuration": {}},
            {"name": "Other telemetry branch", "type": "filter", "configuration": {}},
        ],
        "connections": [
            {"fromIndex": 1, "toIndex": 0, "type": "Post telemetry"},
            {"fromIndex": 1, "toIndex": 2, "type": "Post telemetry"},
        ],
    }

    updated, changed = sanitizer_metadata_update(metadata)
    assert changed is True
    sanitizer_index = [node["name"] for node in updated["nodes"]].index(SANITIZER_NODE_NAME)
    assert {tuple(connection.items()) for connection in updated["connections"]} == {
        (("fromIndex", 1), ("toIndex", 2), ("type", "Post telemetry")),
        (("fromIndex", 1), ("toIndex", sanitizer_index), ("type", "Post telemetry")),
        (("fromIndex", sanitizer_index), ("toIndex", 0), ("type", "Success")),
    }

    repeated, repeated_changed = sanitizer_metadata_update(updated)
    assert repeated == updated
    assert repeated_changed is False


def test_rule_chain_update_disconnects_the_obsolete_post_save_teros_branch() -> None:
    """Keep saved telemetry on the sanitizer path without invoking the broken child chain."""

    metadata = {
        "ruleChainId": {"entityType": "RULE_CHAIN", "id": "root"},
        "nodes": [
            {"name": "Save Timeseries", "type": "save", "configuration": {}},
            {"name": "Message Type Switch", "type": "switch", "configuration": {}},
            {
                "name": "TEROS-22",
                "type": RULE_CHAIN_INPUT_NODE_TYPE,
                "configuration": {"ruleChainId": {"id": "teros"}},
            },
        ],
        "connections": [
            {"fromIndex": 1, "toIndex": 0, "type": "Post telemetry"},
            {"fromIndex": 0, "toIndex": 2, "type": "Success"},
        ],
    }

    updated, changed = sanitizer_metadata_update(metadata)

    assert changed is True
    assert not any(connection.get("toIndex") == 2 for connection in updated["connections"])
    repeated, repeated_changed = sanitizer_metadata_update(updated)
    assert repeated == updated
    assert repeated_changed is False


def test_rule_chain_update_rejects_an_unexpected_teros_route() -> None:
    """Require operator review instead of disconnecting a differently wired child chain."""

    metadata = {
        "ruleChainId": {"entityType": "RULE_CHAIN", "id": "root"},
        "nodes": [
            {"name": "Save Timeseries", "type": "save", "configuration": {}},
            {"name": "Message Type Switch", "type": "switch", "configuration": {}},
            {
                "name": "TEROS-22",
                "type": RULE_CHAIN_INPUT_NODE_TYPE,
                "configuration": {"ruleChainId": {"id": "teros"}},
            },
        ],
        "connections": [
            {"fromIndex": 1, "toIndex": 0, "type": "Post telemetry"},
            {"fromIndex": 1, "toIndex": 2, "type": "Post telemetry"},
        ],
    }

    with pytest.raises(ValueError, match="unexpected inbound path"):
        sanitizer_metadata_update(metadata)


def test_sanitizer_planning_has_a_direct_owner_without_command_reexports() -> None:
    """Keep pure graph planning off the authenticated synchronizer surface."""

    assert rule_chain_owner.__all__ == [
        "RULE_CHAIN_INPUT_NODE_TYPE",
        "SANITIZER_NODE_NAME",
        "sanitizer_metadata_update",
    ]
    assert command_owner.__all__ == ["main"]
    assert not hasattr(command_owner, "test_sanitizer_script")
    assert not hasattr(rule_chain_owner, "load_sanitizer_script")
    for moved_name in rule_chain_owner.__all__:
        assert moved_name not in vars(command_owner)
