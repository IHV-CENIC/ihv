"""Exercise a candidate capture profile without installing it or sending device commands."""

import hashlib
import json
from pathlib import Path

import pytest

from sensors.chirpstack import teros22_capture as m
from sensors.chirpstack.milesight_profile_decoder import execute_decoder
from sensors.influxdb.matric_response import crc6, legacy_checksum, decode_response
from sensors.influxdb.public_api.decoded_measurements import decode_value
from sensors.influxdb.public_quality import matric_reading_quality

FIXTURE = Path("tests/fixtures/operational_evidence/teros22/sdi12-codec-20261112.js")
OBSERVED = b"0\t-313.2 17.4\rv:2\r\n"


def packet(body):
    return bytes([0x0D, 0x68, 1, 0xF1, len(body)]) + body


def test_observed_full_frame_reaches_existing_strict_decoder_intact():
    """Pass the full observed frame through the candidate codec to the strict decoder."""
    script = FIXTURE.read_text()
    original = execute_decoder(script, packet(OBSERVED), device_label="baseline", f_port=2)[
        "data"
    ]
    assert decode_response(original["data_sum"]) is None
    candidate = m.prepare_codec(script)
    decoded = execute_decoder(candidate, packet(OBSERVED), device_label="candidate", f_port=2)[
        "data"
    ]
    assert decoded["data_sum"] == OBSERVED.decode().removesuffix("\r\n")
    assert decoded["BatV"] == original["BatV"] == 3.432
    assert decode_value("matric_potential_kpa", decoded["data_sum"]) == -313.2
    assert decode_value("matric_temperature_c", decoded["data_sum"]) == 17.4
    reading = decode_response(decoded["data_sum"])
    assert reading.checksum_status == "verified"
    assert (
        matric_reading_quality(decoded["data_sum"], reading, "SDI-12-LS-US915-4")[
            "temperature_quality"
        ]
        == "numeric_field_complete"
    )


@pytest.mark.parametrize(
    "potential,temp",
    [
        ("-100000.0", "-40.0"),
        ("0.0", "60.0"),
        ("-1.1", "0.0"),
        ("-100000.000", "-40.000"),
    ],
)
def test_variable_width_frames_preserve_both_values(potential, temp):
    """Keep potential and temperature exact for frames of every supported field width."""
    body = "\t" + potential + " " + temp + "\rk"
    body += legacy_checksum(body)
    body += crc6(body)
    wire = ("0" + body + "\r\n").encode()
    result = m.inspect_capture(packet(wire), address="0", payload_capacity=53)
    assert result["potential_kpa"] == float(potential)
    assert result["temperature_c"] == float(temp)
    assert result["checksum_status"] == "verified"
    output = execute_decoder(
        m.prepare_codec(FIXTURE.read_text()), packet(wire), device_label="candidate", f_port=2
    )["data"]
    assert decode_value("matric_potential_kpa", output["data_sum"]) == float(potential)
    assert decode_value("matric_temperature_c", output["data_sum"]) == float(temp)


@pytest.mark.parametrize(
    "port,wire", [(5, bytes.fromhex("17013002040d68")), (100, OBSERVED), (6, b"ignored")]
)
def test_unmodified_status_debug_and_unsupported_ports(port, wire):
    """Decode status, debug, and unsupported ports the same as the baseline codec."""
    script = FIXTURE.read_text()
    candidate = m.prepare_codec(script)
    assert execute_decoder(
        candidate, wire, device_label="candidate", f_port=port
    ) == execute_decoder(script, wire, device_label="baseline", f_port=port)


@pytest.mark.parametrize("body", [b"\t-552.3 15.", b"\t-618.7 13", b"\t0.0 14.7\rv"])
def test_existing_truncated_measurements_keep_quality_flags(body):
    """Decode truncated frames as the baseline does, and refuse them for commissioning."""
    script = FIXTURE.read_text()
    results = []
    for codec in [script, m.prepare_codec(script)]:
        raw = execute_decoder(codec, packet(body), device_label="fixture", f_port=2)["data"][
            "data_sum"
        ]
        reading = decode_response(raw)
        results.append(
            (
                reading.potential_kpa,
                reading.temperature_raw,
                matric_reading_quality(raw, reading, "SDI-12-LS-US915-1"),
            )
        )
    assert results[0] == results[1]
    with pytest.raises(ValueError):
        m.inspect_capture(packet(body), address="0", payload_capacity=53)


@pytest.mark.parametrize(
    "mutation",
    ["length", "slot", "version", "extra", "binary", "checksum", "address", "capacity"],
)
def test_commissioning_rejects_unsupported_or_incomplete_capture(mutation):
    """Refuse a capture that has any header, content, checksum, address, or size fault."""
    wire = bytearray(packet(OBSERVED))
    address = "0"
    capacity = 53
    if mutation == "length":
        wire[4] -= 1
    if mutation == "slot":
        wire[3] = 0xF2
    if mutation == "version":
        wire[2] = 2
    if mutation == "extra":
        wire += b"junk"
    if mutation == "binary":
        wire[6] = 1
    if mutation == "checksum":
        wire[-3] = ord("3")
    if mutation == "address":
        address = "1"
    if mutation == "capacity":
        capacity = 11
    with pytest.raises(ValueError):
        m.inspect_capture(bytes(wire), address=address, payload_capacity=capacity)


def test_profile_plan_is_candidate_only_and_never_guesses_power_or_conversion_reset():
    """Return an unsent candidate plan that keeps power settings and gates on DATACONV."""
    plan = m.candidate_plan(address="0", payload_capacity=53)
    assert plan["hardware_qualified"] is False and plan["device_commands_sent"] is False
    assert plan["commands"] == [
        "AT+CMDEAR=1,1",
        "AT+COMMAND1=0XR3!,1,0,0",
        "AT+ALLDATAMOD=1",
        "AT+PAYVER=1",
        "AT+DATAUP=0",
    ]
    assert plan["range_endpoint_test_application_bytes"] == 28
    assert plan["preserve"] == [
        "cadence",
        "radio configuration",
        "power settings",
        "unrelated slots",
        "stored records",
        "credentials",
    ]
    assert "DATACONV" in " ".join(plan["activation_gates"])
    with pytest.raises(ValueError):
        m.candidate_plan(address="0", payload_capacity=11)
    with pytest.raises(ValueError):
        m.candidate_plan(address="?!", payload_capacity=53)


def test_changed_source_is_rejected_instead_of_blindly_patched():
    """Refuse to patch a codec source that differs from the known baseline."""
    with pytest.raises(ValueError):
        m.prepare_codec(FIXTURE.read_text() + "\n")


def test_preparation_cli_preserves_source_and_existing_output(tmp_path):
    """Write a candidate with source hashes, refuse to overwrite it, and keep the source."""
    output = tmp_path / "candidate"
    source_before = hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
    assert (
        m.main(
            [
                "prepare",
                "--source",
                str(FIXTURE),
                "--output",
                str(output),
                "--address",
                "0",
                "--payload-capacity",
                "53",
            ]
        )
        == 0
    )
    manifest = json.loads((output / "manifest.json").read_text())
    assert manifest["baseline_codec_sha256"] == source_before
    assert (
        manifest["candidate_codec_sha256"]
        == hashlib.sha256((output / "codec.js").read_bytes()).hexdigest()
    )
    assert manifest["hardware_qualified"] is False
    with pytest.raises(FileExistsError):
        m.main(
            [
                "prepare",
                "--source",
                str(FIXTURE),
                "--output",
                str(output),
                "--address",
                "0",
                "--payload-capacity",
                "53",
            ]
        )
    assert hashlib.sha256(FIXTURE.read_bytes()).hexdigest() == source_before


def test_history_timestamps_and_existing_field_quality_are_preserved():
    """Decode history timestamps and readings the same as the baseline codec."""
    baseline = FIXTURE.read_text()
    candidate = m.prepare_codec(baseline)
    wire = bytes.fromhex("6a96186c100d4401f10b092d3632332e392032362e")
    decoded = [
        execute_decoder(code, wire, device_label="history", f_port=3)["data"]["history"][0]
        for code in [baseline, candidate]
    ]
    assert (
        decoded[0]["timestamp_ms"]
        == decoded[1]["timestamp_ms"]
        == int.from_bytes(wire[:4], "big") * 1000
    )
    readings = [decode_response(row["values"]["data_sum"]) for row in decoded]
    assert readings[0] == readings[1]


def test_manual_checksum_example_and_bad_checksum_cross_candidate_codec():
    """Accept the manual's checksum example and drop the value when the checksum is bad."""
    wire = bytearray(packet(b"0\t-34.8 22.3\rk@l\r\n"))
    candidate = m.prepare_codec(FIXTURE.read_text())

    def value():
        raw = execute_decoder(candidate, bytes(wire), device_label="manual-example", f_port=2)[
            "data"
        ]["data_sum"]
        return decode_value("matric_potential_kpa", raw)

    assert value() == -34.8
    wire[-3] = ord("m")
    assert value() is None


def test_oversize_complete_frame_is_rejected_without_cutting_bytes():
    """Refuse a complete frame over the payload capacity instead of cutting bytes."""
    body = "\t-100000." + "0" * 40 + " -40.0\rk"
    body += legacy_checksum(body)
    body += crc6(body)
    wire = packet(("0" + body + "\r\n").encode())
    assert len(wire) > 53
    with pytest.raises(ValueError):
        m.inspect_capture(wire, address="0", payload_capacity=53)


def test_bad_preparation_input_never_creates_output(tmp_path):
    """Create no output folder when the preparation source is invalid."""
    source = tmp_path / "changed.js"
    source.write_text(FIXTURE.read_text() + "\n")
    output = tmp_path / "candidate"
    with pytest.raises(ValueError):
        m.main(
            [
                "prepare",
                "--source",
                str(source),
                "--output",
                str(output),
                "--address",
                "0",
                "--payload-capacity",
                "38",
            ]
        )
    assert not output.exists()


def test_candidate_keeps_existing_battery_sentinel_guard():
    """Keep the baseline guard that omits the battery value for its sentinel bytes."""
    wire = bytearray(packet(OBSERVED))
    wire[:2] = bytes.fromhex("1c20")
    decoded = execute_decoder(
        m.prepare_codec(FIXTURE.read_text()), bytes(wire), device_label="candidate", f_port=2
    )["data"]
    assert "BatV" not in decoded
