"""Decode ATMOS 41 raw packets and plan missing-only telemetry replay.

This pure owner contains the manufacturer field mapping plus exact and legacy-shifted
reconciliation policy. Network reads, writes, progress reports, and command behavior remain
outside this module.
"""

from __future__ import annotations

import math
import re
from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Mapping
from typing import Any


DEVICE_ID = "a4302a80-afca-11f0-b774-495d95d2e440"
RAW_KEY = "data_data_sum"
BACKFILL_KEYS = (
    "Solar",
    "atmos41Precipitation",
    "Strikes",
    "StrikeDistance",
    "windSpeed",
    "windDirection",
    "gustWindSpeed",
    "airTemperature",
    "vaporPressure",
    "atmosphericPressure",
    "relativeHumidityFraction",
    "relativeHumidity",
    "humiditySensorTemperature",
    "xOrientation",
    "yOrientation",
    "northWindSpeed",
    "eastWindSpeed",
)
LEGACY_RECONCILIATION_KEYS = (
    "Solar",
    "windSpeed",
    "windDirection",
    "airTemperature",
)
ATMOS41_ERROR_CODES = frozenset((-9999.0, -9992.0, -9991.0, -9990.0))
LEGACY_NEAR_TOLERANCE_MS = 10_000
LEGACY_DELAY_TOLERANCE_MS = 10 * 60 * 1000
SIGNED_NUMBER = re.compile(r"[+-](?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")


def parse_atmos41_r0(raw_response: str) -> dict[str, float] | None:
    """Decode replay target fields from one signed R0! response.

    Args:
        raw_response: Retained Dragino ``data_data_sum`` response containing signed fields.

    Returns:
        Derived telemetry keyed by ThingsBoard field name, or ``None`` when the packet lacks
        the complete finite Gen2 field set.
    """

    tokens = SIGNED_NUMBER.findall(raw_response)
    if len(tokens) < 17:
        return None
    values = [float(token) for token in tokens]
    if not all(math.isfinite(value) for value in values):
        return None

    measurements: dict[str, float] = {}

    def add_measurement(key: str, value: float) -> None:
        """Record one available manufacturer measurement."""

        if value not in ATMOS41_ERROR_CODES:
            measurements[key] = value

    add_measurement("Solar", values[0])
    add_measurement("atmos41Precipitation", values[1])
    add_measurement("Strikes", values[2])
    add_measurement("StrikeDistance", values[3])
    add_measurement("windSpeed", values[4])
    add_measurement("windDirection", values[5])
    add_measurement("gustWindSpeed", values[6])
    add_measurement("airTemperature", values[7])
    add_measurement("vaporPressure", values[8])
    add_measurement("atmosphericPressure", values[9])
    relative_humidity_fraction = values[10]
    if relative_humidity_fraction not in ATMOS41_ERROR_CODES:
        measurements["relativeHumidityFraction"] = relative_humidity_fraction
        measurements["relativeHumidity"] = (
            math.floor(relative_humidity_fraction * 10000 + 0.5) / 100
        )
    add_measurement("humiditySensorTemperature", values[11])
    add_measurement("xOrientation", values[12])
    add_measurement("yOrientation", values[13])
    add_measurement("northWindSpeed", values[15])
    add_measurement("eastWindSpeed", values[16])
    return measurements


def existing_timestamps(
    payload: Mapping[str, list[dict[str, Any]]],
) -> dict[str, set[int]]:
    """Index already-persisted backfill values by key and exact timestamp.

    Args:
        payload: Existing ThingsBoard rows grouped by telemetry key.

    Returns:
        Every backfill key mapped to its set of valid integer timestamps.
    """

    timestamps = {key: set() for key in BACKFILL_KEYS}
    for key in BACKFILL_KEYS:
        for row in payload.get(key, []):
            timestamp = row.get("ts")
            if isinstance(timestamp, int):
                timestamps[key].add(timestamp)
    return timestamps


def matched_legacy_timestamps(
    raw_rows: Iterable[Mapping[str, Any]],
    existing_payload: Mapping[str, list[dict[str, Any]]],
) -> dict[str, set[int]]:
    """Match shifted legacy telemetry to its retained raw packet without changing values.

    Legacy calculated fields were usually persisted a few milliseconds after their source raw
    packet. A nearby row therefore counts as present regardless of its value. Unused rows that
    are not near any raw packet may represent a delayed write and count only when their value
    matches an unmatched decoded measurement. Nearby duplicate rows are never allowed to cover
    a different source packet.

    Args:
        raw_rows: Raw packets covering the reconciliation interval plus its tolerance padding.
        existing_payload: Existing target telemetry covering the same padded interval.

    Returns:
        Raw packet timestamps already represented by each shifted legacy key.
    """

    expected: dict[str, list[tuple[int, float]]] = {
        key: [] for key in LEGACY_RECONCILIATION_KEYS
    }
    for row in raw_rows:
        timestamp = row.get("ts")
        raw_response = row.get("value")
        if not isinstance(timestamp, int) or not isinstance(raw_response, str):
            continue
        measurements = parse_atmos41_r0(raw_response)
        if measurements is None:
            continue
        for key in LEGACY_RECONCILIATION_KEYS:
            value = measurements.get(key)
            if value is not None:
                expected[key].append((timestamp, value))

    matched: dict[str, set[int]] = {key: set() for key in LEGACY_RECONCILIATION_KEYS}
    for key, expected_rows in expected.items():
        expected_rows.sort()
        expected_timestamps = [timestamp for timestamp, _value in expected_rows]
        existing_rows: list[tuple[int, float]] = []
        for row in existing_payload.get(key, []):
            timestamp = row.get("ts")
            try:
                value = float(row.get("value"))
            except (TypeError, ValueError):
                continue
            if isinstance(timestamp, int) and math.isfinite(value):
                existing_rows.append((timestamp, value))
        existing_rows.sort()
        existing_timestamps_for_key = [timestamp for timestamp, _value in existing_rows]
        unused = set(range(len(existing_rows)))

        for expected_timestamp, _expected_value in expected_rows:
            lower = bisect_left(
                existing_timestamps_for_key,
                expected_timestamp - LEGACY_NEAR_TOLERANCE_MS,
            )
            upper = bisect_right(
                existing_timestamps_for_key,
                expected_timestamp + LEGACY_NEAR_TOLERANCE_MS,
            )
            candidates = (index for index in range(lower, upper) if index in unused)
            nearest = min(
                candidates,
                key=lambda index: abs(existing_rows[index][0] - expected_timestamp),
                default=None,
            )
            if nearest is not None:
                unused.remove(nearest)
                matched[key].add(expected_timestamp)

        delayed_by_value: dict[float, list[tuple[int, int]]] = {}
        for index in unused:
            existing_timestamp, existing_value = existing_rows[index]
            insertion = bisect_left(expected_timestamps, existing_timestamp)
            neighbor_distances = [
                abs(expected_timestamps[neighbor] - existing_timestamp)
                for neighbor in (insertion - 1, insertion)
                if 0 <= neighbor < len(expected_timestamps)
            ]
            if neighbor_distances and min(neighbor_distances) <= LEGACY_NEAR_TOLERANCE_MS:
                continue
            delayed_by_value.setdefault(existing_value, []).append((existing_timestamp, index))
        for candidates_for_value in delayed_by_value.values():
            candidates_for_value.sort()

        for expected_timestamp, expected_value in expected_rows:
            if expected_timestamp in matched[key]:
                continue
            value_candidates = delayed_by_value.get(expected_value, [])
            candidate_timestamps = [timestamp for timestamp, _index in value_candidates]
            lower = bisect_left(
                candidate_timestamps,
                expected_timestamp - LEGACY_DELAY_TOLERANCE_MS,
            )
            upper = bisect_right(
                candidate_timestamps,
                expected_timestamp + LEGACY_DELAY_TOLERANCE_MS,
            )
            candidates = (
                value_candidates[position]
                for position in range(lower, upper)
                if value_candidates[position][1] in unused
            )
            nearest = min(
                candidates,
                key=lambda candidate: abs(candidate[0] - expected_timestamp),
                default=None,
            )
            if nearest is not None:
                unused.remove(nearest[1])
                matched[key].add(expected_timestamp)

    return matched


def missing_backfill_records(
    raw_rows: Iterable[Mapping[str, Any]],
    *,
    known_timestamps: Mapping[str, set[int]],
    matched_legacy: Mapping[str, set[int]] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Build writes for absent derived values without replacing existing telemetry.

    Args:
        raw_rows: Retained raw ATMOS packets with ``ts`` and ``value`` fields.
        known_timestamps: Existing timestamps grouped by each derived telemetry key.
        matched_legacy: Raw timestamps represented by shifted legacy telemetry rows.

    Returns:
        Timestamp-ordered write records and the number of malformed raw rows skipped.
    """

    records_by_timestamp: dict[int, dict[str, float]] = {}
    invalid_rows = 0
    for row in raw_rows:
        timestamp = row.get("ts")
        raw_response = row.get("value")
        if not isinstance(timestamp, int) or not isinstance(raw_response, str):
            invalid_rows += 1
            continue
        measurements = parse_atmos41_r0(raw_response)
        if measurements is None:
            invalid_rows += 1
            continue
        missing_values: dict[str, float] = {}
        for key, value in measurements.items():
            if (
                matched_legacy is not None
                and key in LEGACY_RECONCILIATION_KEYS
                and timestamp in matched_legacy.get(key, set())
            ):
                continue
            if timestamp not in known_timestamps.get(key, set()):
                missing_values[key] = value
        if missing_values:
            records_by_timestamp.setdefault(timestamp, {}).update(missing_values)
    records = [
        {"ts": timestamp, "values": values}
        for timestamp, values in sorted(records_by_timestamp.items())
    ]
    return records, invalid_rows


__all__ = [
    "BACKFILL_KEYS",
    "DEVICE_ID",
    "LEGACY_DELAY_TOLERANCE_MS",
    "LEGACY_NEAR_TOLERANCE_MS",
    "LEGACY_RECONCILIATION_KEYS",
    "RAW_KEY",
    "existing_timestamps",
    "matched_legacy_timestamps",
    "missing_backfill_records",
    "parse_atmos41_r0",
]
