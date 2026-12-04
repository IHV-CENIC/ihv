"""Answer each soil probe's installed depth at an observation time from its recorded changes.

A probe is keyed by its DevEUI and probe channel. Quad nodes use channels 1-4, and a single
probe uses channel 0. Each change starts a depth at a UTC time and lasts until the next change.
A change without a time applies from the start of the probe's history. Change times must
increase, so two depth periods of one probe cannot overlap.

Soil and matric readings come from probes. A numbered soil field names its quad probe channel,
and every other probe field comes from a single probe.
"""

from bisect import bisect_right
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
from typing import Any

SINGLE_PROBE_CHANNEL = 0
_PROBE_FIELD_PREFIXES = ("soil_", "matric_")
_QUAD_PROBE_FIELD = re.compile(r"soil_(?:water|temperature|conductivity)_([1-4])")
PROBE_DEPTHS_PATH = Path(__file__).absolute().parents[1] / "data/probe_depths.json"
_DEV_EUI = re.compile(r"[0-9a-f]{16}")
_START = datetime.min.replace(tzinfo=timezone.utc)

ProbeKey = tuple[str, int]


def quad_probe_channel(measurement: str) -> int | None:
    """Return the quad probe channel 1-4 of a numbered soil field, or ``None``."""
    match = _QUAD_PROBE_FIELD.fullmatch(measurement)
    return int(match[1]) if match else None


def _change_time(value: Any, name: str) -> datetime | None:
    """Parse one change time. ``None`` means the start of the probe's history."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{name}: give each change time as UTC ISO 8601 text.")
    when = datetime.fromisoformat(value)
    if when.utcoffset() != timedelta(0):
        raise ValueError(f"{name}: give each change time in UTC.")
    return when


def _depth(value: Any, name: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name}: each depth must be a positive number of cm.")
    return float(value)


class ProbeDepths:
    """Recorded depth changes of soil probes, ready for lookups by observation time."""

    def __init__(self, changes: dict[ProbeKey, tuple[list[datetime], list[float]]]) -> None:
        self._changes = changes

    def probes(self) -> set[ProbeKey]:
        """Return each probe key as a lowercase DevEUI and its channel."""
        return set(self._changes)

    def change_rows(self) -> list[tuple[str, int, datetime | None, float]]:
        """Return each change as (DevEUI, channel, start, depth), with ``None`` for the start.

        Rows come in probe order, then in time order within each probe.
        """
        return [
            (dev_eui, channel, None if when == _START else when, depth)
            for (dev_eui, channel), (times, depths) in sorted(self._changes.items())
            for when, depth in zip(times, depths, strict=True)
        ]

    def depth_cm(self, dev_eui: str, channel: int, when: datetime) -> float | None:
        """Return the depth in effect at ``when``, or ``None`` before any recorded depth.

        A change applies from its exact time onward, and the prior depth applies before it.
        """
        times, depths = self._changes.get((dev_eui.casefold(), channel), ([], []))
        index = bisect_right(times, when) - 1
        return depths[index] if index >= 0 else None

    def reading_depth_cm(
        self, dev_eui: str | None, measurement: str, time: str
    ) -> float | None:
        """Return the depth of the probe that took one reading, or ``None`` for other readings.

        ``time`` is ISO 8601 text with a UTC offset. Digits after microseconds drop, so a
        reading never rounds forward across a depth change.

        :raises ValueError: If ``time`` has no UTC offset.
        """
        if not dev_eui or not measurement.startswith(_PROBE_FIELD_PREFIXES):
            return None
        observed = datetime.fromisoformat(time)
        if observed.tzinfo is None:
            raise ValueError(f"Give the reading time {time} with its UTC offset.")
        channel = quad_probe_channel(measurement)
        probe = SINGLE_PROBE_CHANNEL if channel is None else channel
        return self.depth_cm(dev_eui, probe, observed)


def parse_probe_depths(document: dict[str, Any]) -> ProbeDepths:
    """Validate a depth history document and index it by probe.

    :raises ValueError: If the unit is not cm, a probe repeats, or a change is invalid.
    """
    if document.get("unit") != "cm":
        raise ValueError("Record probe depths in cm.")
    changes: dict[ProbeKey, tuple[list[datetime], list[float]]] = {}
    for entry in document["probes"]:
        dev_eui = str(entry.get("dev_eui", "")).casefold()
        channel = entry.get("probe_channel")
        name = f"{dev_eui} channel {channel}"
        if not _DEV_EUI.fullmatch(dev_eui):
            raise ValueError(f"{name}: give a 16-digit hexadecimal DevEUI.")
        if type(channel) is not int or not SINGLE_PROBE_CHANNEL <= channel <= 4:
            raise ValueError(f"{name}: use probe channel 0 for a single probe, or 1-4.")
        if (dev_eui, channel) in changes:
            raise ValueError(f"{name}: list each probe once.")
        records = entry.get("changes") or []
        if not records:
            raise ValueError(f"{name}: record at least one depth change.")
        times: list[datetime] = []
        depths: list[float] = []
        for position, record in enumerate(records):
            when = _change_time(record.get("effective_from"), name)
            if when is None and position:
                raise ValueError(f"{name}: only the first change can apply from the start.")
            when = when or _START
            if times and when <= times[-1]:
                raise ValueError(f"{name}: each change must be later than the one before.")
            times.append(when)
            depths.append(_depth(record.get("depth_cm"), name))
        changes[(dev_eui, channel)] = (times, depths)
    return ProbeDepths(changes)


def load_probe_depths(path: Path = PROBE_DEPTHS_PATH) -> ProbeDepths:
    """Read and validate the repository depth history file."""
    return parse_probe_depths(json.loads(path.read_text()))
