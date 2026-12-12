"""Exercise soil probe depth history through its lookup and the repository depth file."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import stat

import pytest

from sensors.inventory.probe_depth_record import main, record_probe_depth_change
from sensors.inventory.probe_depths import (
    SINGLE_PROBE_CHANNEL,
    load_probe_depths,
    parse_probe_depths,
    quad_probe_channel,
)

ROOT = Path(__file__).parents[3]
QUAD = "a84041d7245dcd90"
SINGLE = "a8404169155dcab2"
MOVED = datetime(2027, 3, 1, 17, 30, tzinfo=timezone.utc)


def probe(dev_eui: str, channel: int, *changes: tuple[str | None, float]) -> dict:
    """Build one probe entry with its depth changes in order."""
    return {
        "dev_eui": dev_eui,
        "probe_channel": channel,
        "changes": [{"effective_from": when, "depth_cm": depth} for when, depth in changes],
    }


def history(*probes: dict) -> dict:
    """Wrap probe entries in the repository file shape."""
    return {"unit": "cm", "probes": list(probes)}


def test_a_redeployment_uses_the_old_depth_before_and_the_new_depth_from_its_time() -> None:
    """A redeployment keeps the old depth until its exact UTC time, then the new depth."""
    depths = parse_probe_depths(
        history(probe(QUAD, 2, (None, 45.72), ("2027-03-01T17:30:00Z", 30.48)))
    )
    before = MOVED - timedelta(microseconds=1)
    assert depths.depth_cm(QUAD, 2, datetime(2025, 6, 1, tzinfo=timezone.utc)) == 45.72
    assert depths.depth_cm(QUAD, 2, before) == 45.72
    assert depths.depth_cm(QUAD, 2, MOVED) == 30.48
    assert depths.depth_cm(QUAD, 2, MOVED + timedelta(days=90)) == 30.48
    # DevEUIs match without regard to case, like the inventory keys.
    assert depths.depth_cm(QUAD.upper(), 2, MOVED) == 30.48


def test_a_first_recorded_deployment_has_no_depth_before_its_time() -> None:
    """A probe whose first change has a time has no depth before that time."""
    depths = parse_probe_depths(history(probe(QUAD, 3, ("2027-03-01T17:30:00Z", 30.48))))
    assert depths.depth_cm(QUAD, 3, MOVED - timedelta(seconds=1)) is None
    assert depths.depth_cm(QUAD, 3, MOVED) == 30.48


def test_single_probes_use_channel_zero_and_other_probes_have_no_depth() -> None:
    """A single probe answers on channel 0, and unlisted channels have no depth."""
    depths = parse_probe_depths(history(probe(SINGLE, SINGLE_PROBE_CHANNEL, (None, 45.72))))
    assert SINGLE_PROBE_CHANNEL == 0
    assert depths.depth_cm(SINGLE, 0, MOVED) == 45.72
    assert depths.depth_cm(SINGLE, 1, MOVED) is None
    assert depths.depth_cm(QUAD, 0, MOVED) is None


@pytest.mark.parametrize(
    ("measurement", "channel"),
    [
        ("soil_water_1", 1),
        ("soil_temperature_4", 4),
        ("soil_conductivity_2", 2),
        ("soil_water", None),
        ("soil_water_5", None),
        ("matric_potential_kpa", None),
    ],
)
def test_numbered_soil_fields_name_their_quad_probe_channel(
    measurement: str, channel: int | None
) -> None:
    """Only a numbered soil field of a quad node names a probe channel."""
    assert quad_probe_channel(measurement) == channel


def test_a_reading_gets_the_depth_of_the_probe_that_took_it() -> None:
    """Soil and matric readings use their probe's depth at the reading's time."""
    depths = parse_probe_depths(
        history(
            probe(QUAD, 2, (None, 45.72), ("2027-03-01T17:30:00Z", 30.48)),
            probe(SINGLE, SINGLE_PROBE_CHANNEL, (None, 40.0)),
        )
    )
    # Digits after microseconds drop, so a reading never rounds forward across a change.
    assert (
        depths.reading_depth_cm(QUAD, "soil_water_2", "2027-03-01T17:29:59.999999999Z")
        == 45.72
    )
    assert depths.reading_depth_cm(QUAD, "soil_water_2", "2027-03-01T17:30:00Z") == 30.48
    assert depths.reading_depth_cm(QUAD, "soil_water_2", "2027-03-01T10:30:00-07:00") == 30.48
    assert depths.reading_depth_cm(QUAD, "soil_water_1", "2027-03-01T17:30:00Z") is None
    assert depths.reading_depth_cm(SINGLE, "soil_temperature", "2027-03-01T17:30:00Z") == 40.0
    assert (
        depths.reading_depth_cm(SINGLE, "matric_potential_kpa", "2027-03-01T17:30:00Z") == 40.0
    )
    for measurement in ("battery_voltage", "probe_temperature"):
        assert depths.reading_depth_cm(SINGLE, measurement, "2027-03-01T17:30:00Z") is None
    assert depths.reading_depth_cm(None, "soil_temperature", "2027-03-01T17:30:00Z") is None
    with pytest.raises(ValueError, match="offset"):
        depths.reading_depth_cm(SINGLE, "soil_temperature", "2027-03-01T17:30:00")


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        (probe(QUAD, 1, (None, 45.72), (None, 30.0)), "start"),
        (probe(QUAD, 1, ("2027-03-01T17:30:00Z", 30.0), (None, 45.72)), "start"),
        (
            probe(QUAD, 1, ("2027-03-01T17:30:00Z", 30.0), ("2027-03-01T17:30:00Z", 20.0)),
            "later",
        ),
        (
            probe(QUAD, 1, ("2027-03-02T00:00:00Z", 30.0), ("2027-03-01T00:00:00Z", 20.0)),
            "later",
        ),
        (probe(QUAD, 1, ("2027-03-01T17:30:00", 30.0)), "UTC"),
        (probe(QUAD, 1, (None, 0)), "depth"),
        (probe(QUAD, 1, (None, float("nan"))), "depth"),
        (probe(QUAD, 1), "change"),
        (probe("not-an-eui", 1, (None, 45.72)), "DevEUI"),
        (probe(QUAD, 5, (None, 45.72)), "channel"),
    ],
)
def test_invalid_histories_are_rejected(entry: dict, message: str) -> None:
    """Each invalid change list fails with a message that names the rule it broke."""
    with pytest.raises(ValueError, match=message):
        parse_probe_depths(history(entry))


def test_a_probe_appears_once() -> None:
    """A probe can appear once without regard to DevEUI case, and the unit must be cm."""
    entry = probe(QUAD, 1, (None, 45.72))
    with pytest.raises(ValueError, match="once"):
        parse_probe_depths(history(entry, {**entry, "dev_eui": QUAD.upper()}))
    with pytest.raises(ValueError, match="cm"):
        parse_probe_depths({**history(entry), "unit": "in"})


def test_the_repository_file_assigns_18_inches_to_every_soil_probe() -> None:
    """The repository file covers every inventory soil probe at the assigned 45.72 cm."""
    depths = load_probe_depths()
    inventory = json.loads((ROOT / "sensors/data/device_block_map.json").read_text())
    expected = set()
    for device in inventory["devices"]:
        name = device.get("device_name") or ""
        if re.fullmatch(r"SE0X-LS-[1-4]", name):
            match = re.search(r"Sensor ([1-4])\b", device.get("label") or "")
            if match:
                expected.add((device["dev_eui"].casefold(), int(match[1])))
        elif re.fullmatch(r"SE01-LS-[1-4]|SDI-12-LS-US915-[1245]", name):
            expected.add((device["dev_eui"].casefold(), SINGLE_PROBE_CHANNEL))
    assert len(expected) == 24
    assert depths.probes() == expected
    for dev_eui, channel in expected:
        assert depths.depth_cm(dev_eui, channel, datetime.now(timezone.utc)) == 45.72


def write_history(path: Path, *probes: dict) -> Path:
    """Write a depth record file in the repository shape."""
    path.write_text(json.dumps({"description": "test", **history(*probes)}, indent=2) + "\n")
    return path


def test_recording_a_redeployment_appends_one_change_in_file_order(tmp_path) -> None:
    """A recorded change applies from its time. Other probes, key order, and mode stay."""
    path = write_history(
        tmp_path / "depths.json",
        probe(QUAD, 2, (None, 45.72)),
        probe(SINGLE, SINGLE_PROBE_CHANNEL, (None, 45.72)),
    )
    # Image builds copy the working tree file, so a private mode would break non-root readers.
    path.chmod(0o644)
    record_probe_depth_change(QUAD.upper(), 2, MOVED, 30.48, path=path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o644
    document = json.loads(path.read_text())
    assert list(document) == ["description", "unit", "probes"]
    assert document["probes"][0]["changes"][-1] == {
        "effective_from": "2027-03-01T17:30:00Z",
        "depth_cm": 30.48,
    }
    depths = load_probe_depths(path)
    assert depths.depth_cm(QUAD, 2, MOVED - timedelta(microseconds=1)) == 45.72
    assert depths.depth_cm(QUAD, 2, MOVED) == 30.48
    assert depths.depth_cm(SINGLE, SINGLE_PROBE_CHANNEL, MOVED) == 45.72


def test_recording_rejects_invalid_changes_and_keeps_the_file(tmp_path) -> None:
    """An earlier time, a bad depth, a non-UTC time, or a nameless new probe keep the file."""
    path = write_history(
        tmp_path / "depths.json", probe(QUAD, 2, (None, 45.72), (MOVED.isoformat(), 30.0))
    )
    before = path.read_text()
    for args, message in (
        ((QUAD, 2, MOVED, 20.0), "later"),
        ((QUAD, 2, MOVED + timedelta(days=1), 0.0), "depth"),
        ((QUAD, 3, MOVED, 20.0), "device name"),
        ((QUAD, 2, datetime(2027, 3, 2), 20.0), "UTC"),
    ):
        with pytest.raises(ValueError, match=message):
            record_probe_depth_change(*args, path=path)
    assert path.read_text() == before
    assert list(tmp_path.iterdir()) == [path]


def test_recording_a_first_deployment_adds_the_probe(tmp_path) -> None:
    """A new probe needs its device name and has no depth before its first change."""
    path = write_history(tmp_path / "depths.json", probe(QUAD, 2, (None, 45.72)))
    record_probe_depth_change(QUAD, 3, MOVED, 30.48, path=path, device_name="SE0X-LS-1")
    entry = json.loads(path.read_text())["probes"][-1]
    assert (entry["device_name"], entry["probe_channel"]) == ("SE0X-LS-1", 3)
    depths = load_probe_depths(path)
    assert depths.depth_cm(QUAD, 3, MOVED - timedelta(seconds=1)) is None
    assert depths.depth_cm(QUAD, 3, MOVED) == 30.48


def test_change_rows_list_each_change_with_a_null_start() -> None:
    """The catalog loader gets one row per change, with None for the start of history."""
    depths = parse_probe_depths(
        history(probe(QUAD, 2, (None, 45.72), ("2027-03-01T17:30:00Z", 30.48)))
    )
    assert depths.change_rows() == [(QUAD, 2, None, 45.72), (QUAD, 2, MOVED, 30.48)]


def test_the_record_command_reports_the_change(tmp_path, capsys) -> None:
    """The command line records one change and prints it, or exits 2 with the rule it broke."""
    path = write_history(tmp_path / "depths.json", probe(QUAD, 2, (None, 45.72)))
    args = ["record", "--dev-eui", QUAD, "--channel", "2", "--depth-cm", "30.48"]
    assert main([*args, "--effective-from", "2027-03-01T17:30:00Z", "--file", str(path)]) == 0
    assert json.loads(capsys.readouterr().out)["depth_cm"] == 30.48
    assert main([*args, "--effective-from", "2027-03-01T17:00:00Z", "--file", str(path)]) == 2
    assert "later" in capsys.readouterr().err
