"""Match retained ATMOS 41 packets with nearby stored air temperatures.

This pure policy owner decodes retained packets, assigns each nearby stored row at most once,
and classifies disagreements for snapshot-verified correction. It performs no ThingsBoard
reads or telemetry writes.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
import math
from typing import Any

from dashboard.thingsboard.atmos41_replay_planning import (
    LEGACY_DELAY_TOLERANCE_MS as _LEGACY_DELAY_TOLERANCE_MS,
    LEGACY_NEAR_TOLERANCE_MS as _LEGACY_NEAR_TOLERANCE_MS,
    parse_atmos41_r0 as _parse_atmos41_r0,
)


@dataclass(frozen=True)
class _ExpectedTemperature:
    """Represent one decoded retained packet used for temperature matching.

    Attributes:
        timestamp: Source packet timestamp in milliseconds.
        value: Decoded finite air temperature.
        raw_response: Original ATMOS response used for disagreement evidence.
    """

    timestamp: int
    value: float
    raw_response: str


@dataclass(frozen=True)
class _ExpectedInventory:
    """Index decoded packets and source-row coverage for one audit interval.

    Attributes:
        rows: Decoded packets in timestamp order, including boundary padding.
        timestamps: Timestamp-only index parallel to ``rows``.
        timestamps_by_value: Source timestamps grouped by exact decoded temperature.
        raw_rows_in_range: Count of retained source rows inside the requested interval.
        invalid_raw_rows: Count of in-range rows that could not be decoded.
        temperature_unavailable_rows: Count of valid in-range packets without a temperature.
    """

    rows: tuple[_ExpectedTemperature, ...]
    timestamps: tuple[int, ...]
    timestamps_by_value: dict[float, tuple[int, ...]]
    raw_rows_in_range: int
    invalid_raw_rows: int
    temperature_unavailable_rows: int


@dataclass(frozen=True)
class _DisagreementEvidence:
    """Carry one classified disagreement and its aggregate-count evidence.

    Attributes:
        payload: Serialized snapshot row consumed by correction planning.
        legacy_split_defect: Whether the stored value is the packet's vapor pressure.
        unique_timestamp_mapping: Whether the stored row maps to exactly one source packet.
        matches_other_raw_value: Whether another nearby packet explains the stored value.
    """

    payload: dict[str, Any]
    legacy_split_defect: bool
    unique_timestamp_mapping: bool
    matches_other_raw_value: bool


def _decode_expected_inventory(
    raw_rows: Iterable[Mapping[str, Any]],
    *,
    start_ts: int,
    end_ts: int,
) -> _ExpectedInventory:
    """Decode retained packets and build timestamp and value indexes.

    Args:
        raw_rows: Retained raw ATMOS packets, including any boundary padding.
        start_ts: Inclusive source-timestamp lower bound for coverage counts.
        end_ts: Inclusive source-timestamp upper bound for coverage counts.

    Returns:
        Sorted decoded rows, matching indexes, and in-range source-row counts.
    """

    decoded_rows: list[_ExpectedTemperature] = []
    raw_rows_in_range = 0
    invalid_raw_rows = 0
    temperature_unavailable_rows = 0
    for row in raw_rows:
        timestamp = row.get("ts")
        raw_response = row.get("value")
        in_range = isinstance(timestamp, int) and start_ts <= timestamp <= end_ts
        if in_range:
            raw_rows_in_range += 1
        if not isinstance(timestamp, int) or not isinstance(raw_response, str):
            if in_range:
                invalid_raw_rows += 1
            continue
        measurements = _parse_atmos41_r0(raw_response)
        if measurements is None:
            if in_range:
                invalid_raw_rows += 1
            continue
        air_temperature = measurements.get("airTemperature")
        if air_temperature is None:
            if in_range:
                temperature_unavailable_rows += 1
            continue
        decoded_rows.append(
            _ExpectedTemperature(
                timestamp=timestamp,
                value=air_temperature,
                raw_response=raw_response,
            )
        )

    decoded_rows.sort(key=lambda row: row.timestamp)
    timestamps_by_value: dict[float, list[int]] = {}
    for row in decoded_rows:
        timestamps_by_value.setdefault(row.value, []).append(row.timestamp)
    return _ExpectedInventory(
        rows=tuple(decoded_rows),
        timestamps=tuple(row.timestamp for row in decoded_rows),
        timestamps_by_value={
            value: tuple(timestamps) for value, timestamps in timestamps_by_value.items()
        },
        raw_rows_in_range=raw_rows_in_range,
        invalid_raw_rows=invalid_raw_rows,
        temperature_unavailable_rows=temperature_unavailable_rows,
    )


def _normalize_stored_rows(
    existing_rows: Iterable[Mapping[str, Any]],
) -> tuple[tuple[int, float], ...]:
    """Return finite stored temperature rows in timestamp order.

    Args:
        existing_rows: Nearby stored ``airTemperature`` telemetry rows.

    Returns:
        Sorted ``(timestamp, value)`` pairs, excluding malformed or non-finite values.
    """

    stored_rows: list[tuple[int, float]] = []
    for row in existing_rows:
        timestamp = row.get("ts")
        try:
            value = float(row.get("value"))
        except (TypeError, ValueError):
            continue
        if isinstance(timestamp, int) and math.isfinite(value):
            stored_rows.append((timestamp, value))
    return tuple(sorted(stored_rows))


def _timestamps_within(
    timestamps: Sequence[int],
    *,
    center: int,
    tolerance_ms: int,
) -> list[int]:
    """Return sorted timestamps inside one inclusive tolerance window.

    Args:
        timestamps: Sorted timestamp sequence.
        center: Timestamp at the center of the match window.
        tolerance_ms: Inclusive distance allowed on either side.

    Returns:
        A list view of timestamps inside the requested window.
    """

    lower = bisect_left(timestamps, center - tolerance_ms)
    upper = bisect_right(timestamps, center + tolerance_ms)
    return list(timestamps[lower:upper])


def _nearest_unused_stored_index(
    raw_timestamp: int,
    *,
    stored_rows: Sequence[tuple[int, float]],
    stored_timestamps: Sequence[int],
    unused_indices: set[int],
) -> int | None:
    """Return the nearest unassigned stored row inside the legacy write window.

    Args:
        raw_timestamp: Source packet timestamp to match.
        stored_rows: Normalized stored telemetry rows in timestamp order.
        stored_timestamps: Timestamp-only index parallel to ``stored_rows``.
        unused_indices: Stored-row indexes that no source packet has claimed.

    Returns:
        The nearest available row index, or ``None`` when the window has no candidate.
    """

    lower = bisect_left(
        stored_timestamps,
        raw_timestamp - _LEGACY_NEAR_TOLERANCE_MS,
    )
    upper = bisect_right(
        stored_timestamps,
        raw_timestamp + _LEGACY_NEAR_TOLERANCE_MS,
    )
    candidates = (index for index in range(lower, upper) if index in unused_indices)
    return min(
        candidates,
        key=lambda index: abs(stored_rows[index][0] - raw_timestamp),
        default=None,
    )


def _classify_disagreement(
    expected: _ExpectedTemperature,
    *,
    stored_timestamp: int,
    stored_value: float,
    inventory: _ExpectedInventory,
) -> _DisagreementEvidence:
    """Classify one mismatched stored value and build its correction evidence.

    Args:
        expected: Decoded source packet selected by one-to-one matching.
        stored_timestamp: Timestamp of the assigned stored telemetry row.
        stored_value: Finite value from the assigned stored telemetry row.
        inventory: Decoded packet indexes used to prove timestamp and value relationships.

    Returns:
        Serialized disagreement evidence plus flags used by aggregate counts.

    Raises:
        AssertionError: If a previously decoded packet can no longer be parsed.
    """

    measurements = _parse_atmos41_r0(expected.raw_response)
    if measurements is None:
        raise AssertionError("Previously decoded ATMOS packet became invalid")
    vapor_pressure = measurements.get("vaporPressure")
    legacy_split_defect = (
        vapor_pressure is not None
        and expected.value <= 0
        and math.isclose(
            stored_value,
            vapor_pressure,
            rel_tol=0.0,
            abs_tol=1e-9,
        )
    )
    nearby_raw_timestamps = _timestamps_within(
        inventory.timestamps,
        center=stored_timestamp,
        tolerance_ms=_LEGACY_NEAR_TOLERANCE_MS,
    )
    unique_timestamp_mapping = nearby_raw_timestamps == [expected.timestamp]
    stored_value_source_timestamps = _timestamps_within(
        inventory.timestamps_by_value.get(stored_value, ()),
        center=stored_timestamp,
        tolerance_ms=_LEGACY_DELAY_TOLERANCE_MS,
    )
    matches_other_raw_value = any(
        timestamp != expected.timestamp for timestamp in stored_value_source_timestamps
    )

    if legacy_split_defect:
        classification = "legacy-plus-split-vapor-pressure"
    elif matches_other_raw_value:
        classification = "unique-timestamp-stale-or-raced-value"
    else:
        classification = "unique-timestamp-unexplained-value"
    proposed_correction: dict[str, Any] | None = {
        "ts": stored_timestamp,
        "value": expected.value,
    }
    if not unique_timestamp_mapping:
        classification = "ambiguous-timestamp-disagreement"
        proposed_correction = None

    return _DisagreementEvidence(
        payload={
            "rawTs": expected.timestamp,
            "storedTs": stored_timestamp,
            "timestampDeltaMs": stored_timestamp - expected.timestamp,
            "rawPacket": expected.raw_response,
            "expectedAirTemperature": expected.value,
            "storedAirTemperature": stored_value,
            "rawVaporPressure": vapor_pressure,
            "classification": classification,
            "nearbyRawCandidateTimestamps": nearby_raw_timestamps,
            "uniqueTimestampMapping": unique_timestamp_mapping,
            "storedValueSourceRawTimestampsWithinTenMinutes": (stored_value_source_timestamps),
            "proposedCorrection": proposed_correction,
        },
        legacy_split_defect=legacy_split_defect,
        unique_timestamp_mapping=unique_timestamp_mapping,
        matches_other_raw_value=matches_other_raw_value,
    )


def _initial_report(inventory: _ExpectedInventory) -> dict[str, Any]:
    """Build the stable JSON-compatible row-audit report shape.

    Args:
        inventory: Decoded source rows and initial coverage counts.

    Returns:
        Empty matching counters initialized with the source coverage totals.
    """

    return {
        "rawRows": inventory.raw_rows_in_range,
        "invalidRawRows": inventory.invalid_raw_rows,
        "temperatureUnavailableRows": inventory.temperature_unavailable_rows,
        "expectedTemperatureRows": 0,
        "nearbyExistingRows": 0,
        "matchingValues": 0,
        "disagreeingValues": 0,
        "provenLegacySplitDefects": 0,
        "unresolvedNearbyDisagreements": 0,
        "uniquelyMappedDisagreements": 0,
        "ambiguousTimestampDisagreements": 0,
        "residualsMatchingOtherRawValues": 0,
        "missingNearbyRows": 0,
        "affectedRows": [],
    }


def _record_disagreement(
    report: dict[str, Any],
    evidence: _DisagreementEvidence,
) -> None:
    """Add one disagreement's mutually exclusive classifications to the report.

    Args:
        report: Mutable row-audit report being assembled.
        evidence: Classified disagreement and aggregate-count flags.
    """

    report["disagreeingValues"] += 1
    if evidence.legacy_split_defect:
        report["provenLegacySplitDefects"] += 1
    else:
        report["unresolvedNearbyDisagreements"] += 1
    if evidence.unique_timestamp_mapping:
        report["uniquelyMappedDisagreements"] += 1
    else:
        report["ambiguousTimestampDisagreements"] += 1
    if not evidence.legacy_split_defect and evidence.matches_other_raw_value:
        report["residualsMatchingOtherRawValues"] += 1
    report["affectedRows"].append(evidence.payload)


def audit_air_temperature_rows(
    raw_rows: Iterable[Mapping[str, Any]],
    existing_rows: Iterable[Mapping[str, Any]],
    *,
    start_ts: int,
    end_ts: int,
) -> dict[str, Any]:
    """Compare nearby stored air temperatures with retained raw-packet values.

    Padded source rows participate in one-to-one matching so a point near a chunk boundary
    cannot be reused. Only source timestamps inside the requested interval contribute to the
    returned counts and disagreement snapshot.

    Args:
        raw_rows: Raw ATMOS packets covering the interval plus near-match padding.
        existing_rows: Stored ``airTemperature`` rows covering the same padded interval.
        start_ts: Inclusive source-timestamp lower bound.
        end_ts: Inclusive source-timestamp upper bound.

    Returns:
        JSON-compatible coverage counts and snapshot rows for disagreeing nearby values.
    """

    inventory = _decode_expected_inventory(
        raw_rows,
        start_ts=start_ts,
        end_ts=end_ts,
    )
    stored_rows = _normalize_stored_rows(existing_rows)
    stored_timestamps = tuple(timestamp for timestamp, _value in stored_rows)
    unused_stored_indices = set(range(len(stored_rows)))
    report = _initial_report(inventory)

    for expected in inventory.rows:
        nearest = _nearest_unused_stored_index(
            expected.timestamp,
            stored_rows=stored_rows,
            stored_timestamps=stored_timestamps,
            unused_indices=unused_stored_indices,
        )
        if not start_ts <= expected.timestamp <= end_ts:
            if nearest is not None:
                unused_stored_indices.remove(nearest)
            continue

        report["expectedTemperatureRows"] += 1
        if nearest is None:
            continue
        unused_stored_indices.remove(nearest)
        report["nearbyExistingRows"] += 1
        stored_timestamp, stored_value = stored_rows[nearest]
        if math.isclose(stored_value, expected.value, rel_tol=0.0, abs_tol=1e-9):
            report["matchingValues"] += 1
            continue
        evidence = _classify_disagreement(
            expected,
            stored_timestamp=stored_timestamp,
            stored_value=stored_value,
            inventory=inventory,
        )
        _record_disagreement(report, evidence)

    report["missingNearbyRows"] = (
        report["expectedTemperatureRows"] - report["nearbyExistingRows"]
    )
    return report


__all__ = ["audit_air_temperature_rows"]
