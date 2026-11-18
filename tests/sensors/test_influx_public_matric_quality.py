"""Protect historical matric decoding and bounded public quality provenance."""

import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys

import pytest

from sensors.influxdb.public_api.decoded_measurements import decode_value
from sensors.influxdb.public_api.deploy import deployment_objects
from sensors.influxdb.public_api.query import Selection, public_rows

NOW = datetime(2026, 9, 18, tzinfo=timezone.utc)
QUALITY = {"response_format", "checksum_status", "potential_quality", "temperature_quality"}
INVENTORY = json.loads(Path("sensors/data/device_block_map.json").read_text())["by_dev_eui"]


def source_csv(raw: str, device: str = "SDI-12-LS-US915-1") -> str:
    """Provide one canonical source identity and deliberately private extra fields."""
    eui = next(k for k, v in INVENTORY.items() if v["device_name"] == device)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["_time", "_value", "dev_eui", "device_name", "private_extra"])
    writer.writerow(["2026-09-17T01:00:00Z", raw, eui, device, "private-marker"])
    return out.getvalue()


@pytest.mark.parametrize(
    "raw,potential,temp",
    [
        ("0.0 16.2v", 0.0, 16.2),
        ("0-11.1 13.4v@N ", -11.1, 13.4),
        ("0.0 9.5v6", 0.0, 9.5),
        ("\t-34.8 22.3\rk@l", -34.8, 22.3),
        ("0.0 14.7\rv", 0.0, 14.7),
        (r"0.0 14.7\rv", 0.0, 14.7),
        (r"-1.1 14.5\r", -1.1, 14.5),
    ],
)
def test_public_matric_accepts_canonical_historical_frames(raw, potential, temp):
    """Both public values recover supported frames without reinterpreting their numbers."""
    assert decode_value("matric_potential_kpa", raw) == potential
    assert decode_value("matric_temperature_c", raw) == temp


@pytest.mark.parametrize(
    "raw",
    [
        "0-11.1 13.4v@O",
        "0.0 9.5v7",
        "0.0 -9992v",
        "-9999 20v",
        "0.0 9.5v6private",
        r"0.0 9.5v\n",
        r"0.0 14.7\rv7",
        r"0.0 14.7\rjunkv",
        r"0.0 -9992\rv",
    ],
)
def test_public_matric_preserves_checksum_and_fault_rejection(raw):
    """Invalid checksums, sentinels and trailing data never yield either public scalar."""
    assert decode_value("matric_potential_kpa", raw) is None
    assert decode_value("matric_temperature_c", raw) is None


@pytest.mark.parametrize(
    "raw,response_format,checksum",
    [
        ("0.0 16.2v", "historical_v_terminated_pair", "unavailable"),
        ("0-11.1 13.4v@N ", "meter_complete_frame", "verified"),
        ("0.0 9.5v6", "meter_partial_frame", "legacy_verified_crc_unavailable"),
        ("-536.5 26.0", "original_pair", "not_present"),
        (r"0.0 14.7\rv", "historical_v_terminated_pair", "unavailable"),
        (r"-1.1 14.5\r", "original_pair", "not_present"),
    ],
)
def test_opt_in_quality_retains_provenance_without_raw_packets(raw, response_format, checksum):
    """Only four approved flags accompany the ordinary scalar and stable alias."""
    default = public_rows(
        source_csv(raw), Selection.parse("measurement=matric_potential_kpa", NOW), b"a" * 32
    )
    selected = Selection.parse("measurement=matric_potential_kpa&include_quality=true", NOW)
    result = public_rows(source_csv(raw), selected, b"a" * 32)
    row = result["readings"][0]
    assert set(default["readings"][0]) == {"time", "sensor", "measurement", "value"}
    assert set(row) == {"time", "sensor", "measurement", "value"} | QUALITY
    assert row["sensor"] == default["readings"][0]["sensor"]
    assert row["response_format"] == response_format
    assert row["checksum_status"] == checksum
    assert row["potential_quality"] == "reported_kpa_calibration_not_validated"
    assert row["temperature_quality"] == "numeric_field_complete"
    encoded = json.dumps(result)
    assert raw not in encoded and "private-marker" not in encoded
    assert not any(eui in encoded for eui in INVENTORY)


@pytest.mark.parametrize("device", ["SDI-12-LS-US915-1", "SDI-12-LS-US915-2"])
@pytest.mark.parametrize("ending", ["", r"\r", r"\r\n"])
def test_cc_unknown_units_remain_identifiable_without_affecting_other_sensors(device, ending):
    """The checkpoint can exclude Cc's uncertain early units without inventing a conversion."""
    result = public_rows(
        source_csv("0.0462 81" + ending, device),
        Selection.parse("measurement=matric_potential_kpa&include_quality=true", NOW),
        b"a" * 32,
    )
    row = result["readings"][0]
    assert row["value"] == 0.0462
    assert row["potential_quality"] == (
        "unknown_first_field_units"
        if device.endswith("-2")
        else "reported_kpa_calibration_not_validated"
    )
    assert row["temperature_quality"] == (
        "unknown_unit_and_incomplete_response"
        if device.endswith("-2")
        else "numeric_prefix_fraction_missing"
    )


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("-20 2", "one_digit_prefix_unrecoverable"),
        ("-20 +2", "one_digit_prefix_unrecoverable"),
        ("-20 26.", "numeric_prefix_fraction_missing"),
        ("-20 26.0", "numeric_field_complete"),
    ],
)
def test_temperature_quality_preserves_literal_field_completeness(raw, expected):
    """Equal numeric values retain their distinct complete and truncated source forms."""
    row = public_rows(
        source_csv(raw),
        Selection.parse("measurement=matric_temperature_c&include_quality=true", NOW),
        b"a" * 32,
    )["readings"][0]
    assert row["temperature_quality"] == expected


@pytest.mark.parametrize("flag", ["TRUE", "1", "", "true&include_quality=false"])
def test_quality_selection_rejects_ambiguous_flags(flag):
    """Quality selection keeps the same strict boolean and duplicate-parameter policy."""
    with pytest.raises(ValueError):
        Selection.parse("include_quality=" + flag, NOW)


def test_direct_measurements_have_no_invented_packet_provenance():
    """Ordinary numeric source rows carry null quality flags when requested."""
    row = public_rows(
        source_csv("12.5"),
        Selection.parse("measurement=temperature&include_quality=true", NOW),
        b"a" * 32,
    )["readings"][0]
    assert row["value"] == 12.5
    assert all(row[name] is None for name in QUALITY)


def test_actual_deployment_payload_imports_without_repository_or_site_packages(tmp_path):
    """All mounted runtime sources work in an isolated standard-library process."""
    config, deployment, *_ = deployment_objects()
    app = tmp_path / "app"
    container = deployment["spec"]["template"]["spec"]["containers"][0]
    for mount in container["volumeMounts"]:
        assert mount["mountPath"].startswith("/app/")
        dest = app / mount["mountPath"].removeprefix("/app/")
        if "subPath" in mount:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(config["data"][mount["subPath"]])
        else:
            dest.mkdir(parents=True, exist_ok=True)
            for name, data in config["data"].items():
                (dest / name).write_text(data)
    program = """import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from sensors.influxdb.public_api.decoded_measurements import decode_value
from sensors.influxdb.public_api import query, server
from sensors.influxdb import matric_response, public_quality
for module in (query,server,matric_response,public_quality):
 assert Path(module.__file__).resolve().is_relative_to(Path(sys.argv[1]).resolve())
assert decode_value("matric_potential_kpa","0.0 16.2v")==0.0
assert decode_value("matric_potential_kpa","0-11.1 13.4v@O") is None
print("isolated payload passed")
"""
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-c", program, str(app)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "isolated payload passed"


@pytest.mark.parametrize(
    "raw,early",
    [
        ("0.0462 81", True),
        (r"-0.0462 81\r\n", True),
        (" 0.0462 81\r\n", True),
        ("0.046 81", False),
        ("0.04620 81", False),
        ("+0.0462 81", False),
        ("0.0462 +81", False),
        ("0.0462 81.0", False),
        ("0.0462 81v", False),
    ],
)
@pytest.mark.parametrize("device", ["SDI-12-LS-US915-1", "SDI-12-LS-US915-2"])
def test_early_shape_policy_through_public_and_notebook_consumers(raw, early, device):
    """Both consumers preserve the same narrow shape and their distinct quality labels."""
    import pandas as pd

    from sensors.influxdb.sensor_csv_decoding import _matric_fields

    public = public_rows(
        source_csv(raw, device),
        Selection.parse("measurement=matric_potential_kpa&include_quality=true", NOW),
        b"a" * 32,
    )["readings"][0]
    notebook = _matric_fields(raw, device, pd.Timestamp("2026-02-01T00:00:00Z"))
    uncertain = early and device == "SDI-12-LS-US915-2"
    assert (public["potential_quality"] == "unknown_first_field_units") == uncertain
    assert (notebook["potential_quality"] == "early_first_field_assumed_kpa") == uncertain
    assert public["value"] == notebook["matric_potential_kpa"]


def test_missing_identity_retains_public_early_unit_uncertainty():
    """Public decoding remains conservative when the source identity is unavailable."""
    from sensors.influxdb.matric_response import decode_response
    from sensors.influxdb.public_quality import matric_reading_quality

    raw = "0.0462 81"
    reading = decode_response(raw)
    assert reading is not None
    assert (
        matric_reading_quality(raw, reading, None)["potential_quality"]
        == "unknown_first_field_units"
    )
