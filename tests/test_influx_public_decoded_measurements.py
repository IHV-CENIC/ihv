"""Protect decoded ATMOS and matric values, source selection, and pagination."""

import csv
import io
import json
from datetime import datetime, timezone

import pytest

from sensors.influxdb.public_api.decoded_measurements import (
    ATMOS_FIELDS,
    DECODED_FIELDS,
    decode_value,
    source_devices,
)
from sensors.influxdb.public_api.query import Selection, public_rows
from sensors.influxdb.public_api.deploy import deployment_objects
from sensors.influxdb.sensor_notebook_sources import decode_atmos41_response

ATMOS = "0+286.6+0.000+0+0+2.53+152.5+3.08+20.2+1.48+101.10+0.63+22.8-0.1-1.5+0-2.25+1."
NOW = datetime(2026, 9, 18, tzinfo=timezone.utc)


def packet_csv(*packets: str) -> str:
    """Build upstream CSV with private metadata that must never reach callers."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["", "result", "table", "_time", "_value", "dev_eui", "device_name"])
    for index, packet in enumerate(packets):
        writer.writerow(
            [
                "",
                "_result",
                0,
                f"2026-09-17T01:00:{index:02}Z",
                packet,
                "private-eui",
                "private-name",
            ]
        )
    return output.getvalue()


def test_atmos_reuses_all_existing_numeric_decoder_fields() -> None:
    """Retain the established field order and humidity conversion for all outputs."""
    expected = decode_atmos41_response(ATMOS)
    assert set(expected) == set(ATMOS_FIELDS)
    for field in ATMOS_FIELDS:
        assert decode_value("atmos_" + field, ATMOS) == expected[field]
    assert decode_value("atmos_relative_humidity_percent", ATMOS) == 63.0
    assert decode_value("atmos_atmospheric_pressure_kpa", ATMOS) == 101.1
    assert decode_value("atmos_north_wind_speed_m_s", ATMOS) == -2.25


@pytest.mark.parametrize("ending", [r"\r", r"\n", r"\r\n", r"\r\n\r\n"])
def test_atmos_accepts_retained_escaped_line_endings(ending: str) -> None:
    """Keep every scalar when retained transport framing follows a complete response."""
    expected = (
        286.6,
        0.0,
        0.0,
        0.0,
        2.53,
        152.5,
        3.08,
        20.2,
        1.48,
        101.1,
        63.0,
        22.8,
        -0.1,
        -1.5,
        -2.25,
        1.0,
    )
    for field, value in zip(ATMOS_FIELDS, expected, strict=True):
        assert decode_value("atmos_" + field, " \t" + ATMOS + ending + "\r\n ") == value


@pytest.mark.parametrize(
    "packet",
    [
        ATMOS + r"\rjunk",
        ATMOS + r"\r\n+123",
        ATMOS + r"\r\t",
        ATMOS + "\\",
        r"\r" + ATMOS,
        ATMOS.replace("+20.2", r"+20.2\r"),
        "0+1+2" + r"\r\n",
    ],
)
def test_atmos_escaped_framing_does_not_admit_malformed_payloads(packet: str) -> None:
    """Reject extra text, fields, interior framing, and incomplete numeric responses."""
    for field in ATMOS_FIELDS:
        assert decode_value("atmos_" + field, packet) is None


def test_atmos_escaped_framing_preserves_public_response_shape() -> None:
    """Return the retained observation without exposing its raw transport framing."""
    result = public_rows(
        packet_csv(ATMOS + r"\r\n"),
        Selection.parse("measurement=atmos_air_temperature_c", NOW),
        b"a" * 32,
    )
    assert len(result["readings"]) == 1
    row = result["readings"][0]
    assert row["value"] == 20.2
    assert set(row) == {"time", "sensor", "measurement", "value"}
    assert "private-" not in json.dumps(result)
    assert ATMOS not in json.dumps(result)


@pytest.mark.parametrize("packet", ["-536.5 26.", "0-536.5+26.0", " -536.5 26\r\n"])
def test_matric_formats_keep_negative_kpa_and_temperature(packet: str) -> None:
    """Decode retained numeric pairs and complete SDI responses without unit changes."""
    assert decode_value("matric_potential_kpa", packet) == -536.5
    assert decode_value("matric_temperature_c", packet) == 26.0


@pytest.mark.parametrize(
    "packet",
    [
        "-9999 26",
        "-536.5 -9992",
        "0-9992+26",
        "NaN 26",
        "-1 2 extra-private-data",
        "-1 2 3",
        "-1",
        "0+1e999+2",
    ],
)
def test_matric_faults_and_malformed_responses_emit_neither_field(packet: str) -> None:
    """A faulty or malformed pair is omitted from both public measurements."""
    for name in ("matric_potential_kpa", "matric_temperature_c"):
        assert decode_value(name, packet) is None


@pytest.mark.parametrize(
    "packet", [ATMOS.replace("+20.2", "-9999"), "0+1+2", ATMOS + "+123", ATMOS + "private-id"]
)
def test_atmos_fault_or_malformed_temperature_is_omitted(packet: str) -> None:
    """Return no sensor sentinel and never parse arbitrary trailing payload text."""
    assert decode_value("atmos_air_temperature_c", packet) is None


def test_source_contract_does_not_decode_uv_or_other_sdi_payloads() -> None:
    """Restrict ATMOS and matric decoding to their explicit sensor inventory."""
    assert source_devices("atmos_air_temperature_c") == ("SDI-12-LS-US915-3",)
    assert source_devices("matric_potential_kpa") == tuple(
        f"SDI-12-LS-US915-{i}" for i in (1, 2, 4, 5)
    )
    for name in DECODED_FIELDS:
        query = Selection.parse("measurement=" + name, NOW).flux()
        assert "r.device_name" in query
        assert "toFloat" not in query
        assert "SDI-12-LS-US915-6" not in query


def test_decoder_filters_advance_past_empty_pages_without_leaking_raw_packets() -> None:
    """A page of invalid source rows must retain a usable continuation cursor."""
    selection = Selection.parse("measurement=matric_potential_kpa&limit=1&offset=7", NOW)
    empty = public_rows(packet_csv("-9999 20", "-536.5 26"), selection, b"a" * 32)
    assert empty["readings"] == []
    assert empty["next_offset"] == 8
    following = public_rows(
        packet_csv("-536.5 26"),
        Selection.parse("measurement=matric_potential_kpa&limit=1&offset=8", NOW),
        b"a" * 32,
    )
    assert following["readings"][0]["value"] == -536.5
    assert following["next_offset"] is None
    assert not any(
        value in json.dumps(following)
        for value in ("private-eui", "private-name", "-536.5 26")
    )


def test_atmos_output_contains_only_one_selected_scalar() -> None:
    """Raw weather packets never appear in the public response."""
    result = public_rows(
        packet_csv(ATMOS), Selection.parse("measurement=atmos_solar_w_m2", NOW), b"a" * 32
    )
    row = result["readings"][0]
    assert row["value"] == 286.6
    assert set(row) == {"time", "sensor", "measurement", "value"}
    assert ATMOS not in json.dumps(result)


def test_deployment_includes_shared_atmos_decoder() -> None:
    """Bind the common decoder source to the same immutable revision as the API."""
    config, deployment, *_ = deployment_objects()
    assert "def decode_atmos41_response(" in config["data"]["sensor_notebook_sources.py"]
    mounts = deployment["spec"]["template"]["spec"]["containers"][0]["volumeMounts"]
    assert any(mount.get("subPath") == "sensor_notebook_sources.py" for mount in mounts)
