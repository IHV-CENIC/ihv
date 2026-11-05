"""Verify UV-A and PurpleAir scalar selection without exposing source identities."""

import csv
from datetime import datetime, timezone
import io
import json

import pytest

from sensors.influxdb.public_api.query import PURPLEAIR_FIELDS, Selection, public_rows
from sensors.purpleair.influxdb_sink import DEVICE_NAME
from sensors.purpleair.telemetry import _NUMERIC_FIELDS
from sensors.chirpstack.apogee_uv_contract import CHIRPSTACK_DEVICE_NAME, UV_FIELD

NOW = datetime(2026, 9, 18, tzinfo=timezone.utc)


def source_csv(identity_column: str = "sensor_index") -> str:
    """Include forbidden fields to prove responses are built from the public schema."""
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(
        [
            "",
            "result",
            "table",
            "_time",
            "_value",
            identity_column,
            "sensorName",
            "latitude",
            "longitude",
            "firmwareVersion",
        ]
    )
    writer.writerow(
        [
            "",
            "_result",
            0,
            "2026-09-17T22:00:00.123456789Z",
            "12.5",
            "private-sensor-identity",
            "private-device-name",
            "private-latitude",
            "private-longitude",
            "private-firmware",
        ]
    )
    return stream.getvalue()


def test_purpleair_includes_only_the_environmental_contract() -> None:
    """Publish both PM estimates and channels plus the three stored weather fields."""
    assert len(PURPLEAIR_FIELDS) == 15
    assert set(PURPLEAIR_FIELDS.values()) <= set(_NUMERIC_FIELDS.values())
    assert not set(PURPLEAIR_FIELDS.values()) & {
        "latitude",
        "longitude",
        "sensorName",
        "wifiRssiDbm",
        "uptimeSeconds",
    }
    for alias, field in PURPLEAIR_FIELDS.items():
        selection = Selection.parse("measurement=" + alias, NOW)
        query = selection.flux()
        assert 'r._measurement == "purpleair"' in query
        assert f'r._field == "{field}"' in query
        assert "exists r.sensor_index" in query
        assert DEVICE_NAME in query
        assert "dev_eui" not in query
        assert "sensor_index" in query
        result = public_rows(source_csv(), selection, b"x" * 32)
        assert result["readings"][0]["value"] == 12.5
        assert set(result["readings"][0]) == {"time", "sensor", "measurement", "value"}
        metadata = public_rows(
            source_csv(),
            Selection.parse("measurement=" + alias + "&include_metadata=true", NOW),
            b"x" * 32,
        )["readings"][0]
        assert metadata["dev_eui"] is None
        assert metadata["device_name"] is None
        assert metadata["latitude"] is None
        assert "private-" not in json.dumps(result)
        assert result["readings"][0]["time"].endswith(".123456789Z")


def test_purpleair_alias_stays_stable_across_channels_and_weather_fields() -> None:
    """One physical sensor has one public alias without colliding with LoRaWAN IDs."""
    aliases = {
        public_rows(source_csv(), Selection.parse("measurement=" + alias, NOW), b"x" * 32)[
            "readings"
        ][0]["sensor"]
        for alias in PURPLEAIR_FIELDS
    }
    assert len(aliases) == 1
    lorawan = public_rows(
        source_csv("dev_eui"), Selection.parse("measurement=temperature", NOW), b"x" * 32
    )["readings"][0]["sensor"]
    assert lorawan not in aliases


def test_purpleair_requires_its_own_private_identity_column() -> None:
    """A missing source identity cannot silently fall back to an unrelated tag."""
    with pytest.raises(ValueError, match="Missing upstream sensor identity"):
        public_rows(
            source_csv("dev_eui"),
            Selection.parse("measurement=purpleair_temperature_f", NOW),
            b"x" * 32,
        )


@pytest.mark.parametrize(
    "measurement",
    [
        "purpleair_latitude",
        "purpleair_longitude",
        "purpleair_sensor_index",
        "purpleair_sensorName",
        "purpleair_wifiRssiDbm",
    ],
)
def test_private_purpleair_fields_cannot_be_selected(measurement: str) -> None:
    """Metadata fields remain inaccessible even when the source bucket contains them."""
    with pytest.raises(ValueError):
        Selection.parse("measurement=" + measurement, NOW)


def test_apogee_uv_uses_the_canonical_field_and_device() -> None:
    """Expose irradiance in source W/m2 from the known UV sensor only."""
    selection = Selection.parse("measurement=uv_a_irradiance_w_m2", NOW)
    query = selection.flux()
    assert f"device_frmpayload_data_{UV_FIELD}" in query
    assert CHIRPSTACK_DEVICE_NAME in query
    assert 'r._field == "value"' in query
    result = public_rows(source_csv("dev_eui"), selection, b"x" * 32)
    assert result["readings"][0]["value"] == 12.5
    assert "private-" not in json.dumps(result)
