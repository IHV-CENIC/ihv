"""Exercise soil probe depth history through its lookup and the repository depth file."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re

import pytest

from sensors.influxdb.probe_depths import (
    SINGLE_PROBE_CHANNEL,
    load_probe_depths,
    parse_probe_depths,
)

ROOT = Path(__file__).parents[2]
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
    depths = parse_probe_depths(history(probe(QUAD, 3, ("2027-03-01T17:30:00Z", 30.48))))
    assert depths.depth_cm(QUAD, 3, MOVED - timedelta(seconds=1)) is None
    assert depths.depth_cm(QUAD, 3, MOVED) == 30.48


def test_single_probes_use_channel_zero_and_other_probes_have_no_depth() -> None:
    depths = parse_probe_depths(history(probe(SINGLE, SINGLE_PROBE_CHANNEL, (None, 45.72))))
    assert SINGLE_PROBE_CHANNEL == 0
    assert depths.depth_cm(SINGLE, 0, MOVED) == 45.72
    assert depths.depth_cm(SINGLE, 1, MOVED) is None
    assert depths.depth_cm(QUAD, 0, MOVED) is None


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
    with pytest.raises(ValueError, match=message):
        parse_probe_depths(history(entry))


def test_a_probe_appears_once() -> None:
    entry = probe(QUAD, 1, (None, 45.72))
    with pytest.raises(ValueError, match="once"):
        parse_probe_depths(history(entry, {**entry, "dev_eui": QUAD.upper()}))
    with pytest.raises(ValueError, match="cm"):
        parse_probe_depths({**history(entry), "unit": "in"})


def test_the_repository_file_assigns_18_inches_to_every_soil_probe() -> None:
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
