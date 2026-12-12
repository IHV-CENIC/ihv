"""Protect the opt-in probe depth field of the public readings API and its client contract."""

import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import subprocess
import sys

import pytest

from sensors.inventory import probe_depths
from sensors.influxdb.public_api import query
from sensors.influxdb.public_api.query import Selection, public_rows
from sensors.influxdb.public_readings import PublicReadingsContract
from tests.support.native_image_context import unpack_native_context

NOW = datetime(2027, 3, 2, tzinfo=timezone.utc)
INVENTORY = json.loads(Path("sensors/data/device_block_map.json").read_text())["by_dev_eui"]
ALIAS = "sensor-" + "a" * 24


def dev_eui(device: str) -> str:
    """Return the inventory DevEUI of one named device."""
    return next(key for key, value in INVENTORY.items() if value["device_name"] == device)


def source_csv(*rows: tuple[str, str, str]) -> str:
    """Build an upstream page from (time, value, DevEUI) rows."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["_time", "_value", "dev_eui"])
    writer.writerows(rows)
    return out.getvalue()


def depths(measurement: str, raw: str, query_text: str = "") -> list[float | None]:
    """Return the depth of each public row for one measurement."""
    selection = Selection.parse(
        f"measurement={measurement}&include_depth=true{query_text}", NOW
    )
    return [row["depth_cm"] for row in public_rows(raw, selection, b"k" * 32)["readings"]]


def test_depth_is_opt_in_and_keeps_strict_flags() -> None:
    """Rows carry depth_cm only with include_depth=true, and the flag takes true or false."""
    raw = source_csv(("2026-06-01T00:00:00Z", "21.5", dev_eui("SE0X-LS-1")))
    for text in ("measurement=soil_water_1", "measurement=soil_water_1&include_depth=false"):
        rows = public_rows(raw, Selection.parse(text, NOW), b"k" * 32)["readings"]
        assert "depth_cm" not in rows[0]
    for flag, message in (
        ("TRUE", "include_depth"),
        ("1", "include_depth"),
        ("", "include_depth"),
        ("true&include_depth=false", "Duplicate"),
    ):
        with pytest.raises(ValueError, match=message):
            Selection.parse("measurement=soil_water_1&include_depth=" + flag, NOW)
    # The parser allows eight fields, so a request can use every parameter at once.
    every_flag = "&".join(
        f"{name}=true" for name in ("include_metadata", "include_quality", "include_depth")
    )
    window = "start=2027-03-01T00:00:00Z&stop=2027-03-02T00:00:00Z&limit=5&offset=0"
    selection = Selection.parse(f"measurement=soil_water_1&{window}&{every_flag}", NOW)
    assert (
        selection.include_metadata,
        selection.include_quality,
        selection.include_depth,
    ) == (
        True,
        True,
        True,
    )


def test_probe_readings_get_the_recorded_depth_and_others_get_null() -> None:
    """Quad, single SE01, and TEROS readings use the depth record, and others have none."""
    when = "2026-06-01T00:00:00Z"
    assert depths("soil_water_1", source_csv((when, "21.5", dev_eui("SE0X-LS-1")))) == [45.72]
    assert depths("soil_temperature", source_csv((when, "14.0", dev_eui("SE01-LS-1")))) == [
        45.72
    ]
    teros = source_csv((when, "0.0 16.2v", dev_eui("SDI-12-LS-US915-1")))
    assert depths("matric_potential_kpa", teros) == [45.72]
    assert depths("temperature", source_csv((when, "21.5", dev_eui("SE01-LS-1")))) == [None]


def test_purpleair_rows_carry_a_null_depth() -> None:
    """PurpleAir rows use a provider identity, not a DevEUI, and carry a null depth."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["_time", "_value", "sensor_index"])
    writer.writerow(["2027-03-01T00:00:00Z", "12.5", "12345"])
    assert depths(next(iter(query.PURPLEAIR_FIELDS)), out.getvalue()) == [None]


def test_rows_with_every_opt_in_group_pass_the_strict_client() -> None:
    """Depth, quality, and metadata rows from the API pass a client that requests all three."""
    raw = source_csv(("2026-06-01T00:00:00Z", "0.0 16.2v", dev_eui("SDI-12-LS-US915-1")))
    flags = "include_metadata=true&include_quality=true&include_depth=true"
    selection = Selection.parse(f"measurement=matric_potential_kpa&{flags}", NOW)
    page = dict(public_rows(raw, selection, b"k" * 32))
    contract = PublicReadingsContract(
        include_metadata=True, include_quality=True, include_depth=True
    )
    (row,) = contract.readings(page, "matric_potential_kpa")
    assert set(row) == set(contract.columns)
    assert (row["device_name"], row["depth_cm"]) == ("SDI-12-LS-US915-1", 45.72)


def test_a_redeployment_changes_the_depth_at_its_exact_time(monkeypatch) -> None:
    """The API answers the old depth before a change and the new depth from its time."""
    eui = dev_eui("SE0X-LS-1")
    history = {
        "unit": "cm",
        "probes": [
            {
                "dev_eui": eui,
                "probe_channel": 2,
                "changes": [
                    {"effective_from": None, "depth_cm": 45.72},
                    {"effective_from": "2027-03-01T17:30:00Z", "depth_cm": 30.48},
                ],
            }
        ],
    }
    monkeypatch.setattr(query, "_PROBE_DEPTHS", probe_depths.parse_probe_depths(history))
    raw = source_csv(
        ("2027-03-01T17:29:59.999999999Z", "20.1", eui),
        ("2027-03-01T17:30:00Z", "20.2", eui),
        ("2027-03-01T18:00:00Z", "20.3", eui),
    )
    assert depths("soil_water_2", raw) == [45.72, 30.48, 30.48]


def test_the_client_contract_requires_a_valid_depth_only_when_requested() -> None:
    """The strict client adds depth_cm last, checks it, and rejects it when unrequested."""
    contract = PublicReadingsContract(include_depth=True)
    assert contract.columns == ("time", "sensor", "measurement", "value", "depth_cm")
    assert contract.query_flags == {"include_depth": "true"}
    assert PublicReadingsContract(True, True, True).query_flags == dict.fromkeys(
        ("include_metadata", "include_quality", "include_depth"), "true"
    )
    base = {"time": "2027-03-01T00:00:00Z", "sensor": ALIAS, "measurement": "soil_water_1"}
    good = [
        {**base, "value": 1.0, "depth_cm": 45.72},
        {**base, "value": 2.0, "depth_cm": None},
    ]
    assert list(contract.readings({"readings": good}, "soil_water_1")) == good
    for depth in (0, -3.0, float("inf"), True, "45.72"):
        page = {"readings": [{**base, "value": 1.0, "depth_cm": depth}]}
        with pytest.raises(ValueError, match="depth"):
            list(contract.readings(page, "soil_water_1"))
    with pytest.raises(ValueError, match="Unexpected fields"):
        list(contract.readings({"readings": [{**base, "value": 1.0}]}, "soil_water_1"))
    with pytest.raises(ValueError, match="Unexpected fields"):
        list(PublicReadingsContract().readings({"readings": good}, "soil_water_1"))


def test_the_deployment_payload_answers_depths_without_the_repository(tmp_path) -> None:
    """The API image context carries the depth lookup and the depth record."""
    app = unpack_native_context(tmp_path, "influx-public-api")
    program = """import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from sensors.influxdb.public_api import query
assert Path(query.__file__).resolve().is_relative_to(Path(sys.argv[1]).resolve())
depths = query._PROBE_DEPTHS
print(depths.reading_depth_cm(sys.argv[2], "soil_water_1", "2026-06-01T00:00:00Z"))
"""
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-c", program, str(app), dev_eui("SE0X-LS-1")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "45.72"
