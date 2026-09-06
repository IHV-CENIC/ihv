"""Exercise the shared pre-delivery sensor sentinel policy."""

from __future__ import annotations

import pytest

from dashboard.chirpstack.sensor_telemetry_safety import sanitize_sensor_object


def test_dragino_invalid_ports_battery_and_probe_values_are_withheld() -> None:
    """Withhold every value from an out-of-range battery reading on an unexpected port."""

    assert (
        sanitize_sensor_object(
            {"BatV": 27.286, "data_sum": "corrupt"},
            device_name="SDI-12-LS-US915-4",
            f_port=6,
        )
        == {}
    )
    assert sanitize_sensor_object(
        {"BatV": 7.2, "data_sum": "valid"},
        device_name="SDI-12-LS-US915-2",
        f_port=2,
    ) == {"data_sum": "valid"}
    assert sanitize_sensor_object(
        {
            "temp_DS18B20": 327.6,
            "s_flag": 0,
            "temp_SOIL1": 23.1,
            "water_SOIL1": 15.4,
            "conduct_SOIL1": 54,
        },
        device_name="SE0X-LS-1",
        f_port=2,
    ) == {
        "s_flag": 0,
        "externalTemperatureSensorAvailable": False,
        "soilProbeAvailable": False,
    }


@pytest.mark.parametrize(
    ("device_name", "payload", "expected"),
    (
        (
            "SDI-12-LS-US915-2",
            {"matric_potential": -9999, "temp": -9992},
            {"teros22MeasurementAvailable": False},
        ),
        (
            "EM500-CO2-915M-1",
            {"co2": 65535, "pressure": 6553.5, "temperature": -0.1, "humidity": 127.5},
            {"em500Co2MeasurementAvailable": False},
        ),
        (
            "EM500-PP-4842",
            {"pressure": 65533},
            {"em500PressureMeasurementAvailable": False},
        ),
    ),
)
def test_documented_sensor_sentinels_match_thingsboard_policy(
    device_name: str,
    payload: dict[str, object],
    expected: dict[str, object],
) -> None:
    """Apply the same documented sentinel policy the ThingsBoard sanitizer uses."""

    assert sanitize_sensor_object(payload, device_name=device_name, f_port=2) == expected


def test_valid_and_unrelated_values_remain_available() -> None:
    """Keep valid readings, and leave a device outside the policy untouched."""

    assert sanitize_sensor_object(
        {"temp_DS18B20": 20.2, "temp_SOIL": 23.1},
        device_name="SE01-LS-1",
        f_port=2,
    ) == {
        "temp_DS18B20": 20.2,
        "temp_SOIL": 23.1,
        "externalTemperatureSensorAvailable": True,
        "soilProbeAvailable": True,
    }
    assert sanitize_sensor_object(
        {"temp_DS18B20": 327.6},
        device_name="Apogee SU-221 UV",
        f_port=2,
    ) == {"temp_DS18B20": 327.6}
