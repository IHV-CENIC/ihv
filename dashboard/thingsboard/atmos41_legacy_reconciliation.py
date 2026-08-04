"""Match shifted legacy ATMOS telemetry to retained raw source packets.

The historical calculated fields wrote a small subset of ATMOS measurements after their raw
packet timestamps. This pure owner normalizes the retained rows, performs one-to-one
near-window matching first, and then applies the bounded value-based delayed-write policy.
Packet decoding remains in :mod:`dashboard.thingsboard.atmos41_replay_planning`.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Mapping
import math
from typing import Any

from dashboard.thingsboard.atmos41_replay_planning import parse_atmos41_r0


LEGACY_NEAR_TOLERANCE_MS = 10_000
LEGACY_DELAY_TOLERANCE_MS = 10 * 60 * 1000
_LEGACY_RECONCILIATION_KEYS = (
    "Solar",
    "windSpeed",
    "windDirection",
    "airTemperature",
)

_TimestampedValue = tuple[int, float]
_IndexedTimestamp = tuple[int, int]


def _expected_rows_by_key(
    raw_rows: Iterable[Mapping[str, Any]],
) -> dict[str, list[_TimestampedValue]]:
    """Decode valid raw packets into timestamped legacy measurements.

    Args:
        raw_rows: Retained raw ATMOS packets with ``ts`` and ``value`` fields.

    Returns:
        Decoded timestamp/value pairs grouped by each legacy telemetry key.
    """

    expected = {key: [] for key in _LEGACY_RECONCILIATION_KEYS}
    for row in raw_rows:
        timestamp = row.get("ts")
        raw_response = row.get("value")
        if not isinstance(timestamp, int) or not isinstance(raw_response, str):
            continue
        measurements = parse_atmos41_r0(raw_response)
        if measurements is None:
            continue
        for key in _LEGACY_RECONCILIATION_KEYS:
            value = measurements.get(key)
            if value is not None:
                expected[key].append((timestamp, value))
    return expected


def _valid_existing_rows(
    rows: Iterable[Mapping[str, Any]],
) -> list[_TimestampedValue]:
    """Normalize finite existing telemetry rows into timestamp/value pairs.

    Args:
        rows: Existing ThingsBoard rows for one telemetry key.

    Returns:
        Valid rows sorted by timestamp and then value.
    """

    normalized: list[_TimestampedValue] = []
    for row in rows:
        timestamp = row.get("ts")
        try:
            value = float(row.get("value"))
        except (TypeError, ValueError):
            continue
        if isinstance(timestamp, int) and math.isfinite(value):
            normalized.append((timestamp, value))
    return sorted(normalized)


def _nearest_unused_index(
    timestamps: list[int],
    unused: set[int],
    *,
    target: int,
    tolerance: int,
) -> int | None:
    """Return the nearest unused row index within one inclusive time window.

    Args:
        timestamps: Sorted row timestamps whose indexes identify candidate rows.
        unused: Candidate indexes that have not represented another source packet.
        target: Source timestamp to match.
        tolerance: Maximum absolute timestamp difference in milliseconds.

    Returns:
        The nearest available row index, or ``None`` when the window has no candidate.
    """

    lower = bisect_left(timestamps, target - tolerance)
    upper = bisect_right(timestamps, target + tolerance)
    return min(
        (index for index in range(lower, upper) if index in unused),
        key=lambda index: abs(timestamps[index] - target),
        default=None,
    )


def _match_nearby_rows(
    expected_rows: list[_TimestampedValue],
    existing_rows: list[_TimestampedValue],
) -> tuple[set[int], set[int]]:
    """Consume at most one nearby existing row for each expected source packet.

    Args:
        expected_rows: Sorted decoded source timestamp/value pairs for one key.
        existing_rows: Sorted persisted timestamp/value pairs for the same key.

    Returns:
        Matched source timestamps and indexes of existing rows still available.
    """

    existing_timestamps = [timestamp for timestamp, _value in existing_rows]
    unused = set(range(len(existing_rows)))
    matched: set[int] = set()
    for expected_timestamp, _expected_value in expected_rows:
        nearest = _nearest_unused_index(
            existing_timestamps,
            unused,
            target=expected_timestamp,
            tolerance=LEGACY_NEAR_TOLERANCE_MS,
        )
        if nearest is not None:
            unused.remove(nearest)
            matched.add(expected_timestamp)
    return matched, unused


def _delayed_candidates_by_value(
    expected_timestamps: list[int],
    existing_rows: list[_TimestampedValue],
    unused: set[int],
) -> dict[float, list[_IndexedTimestamp]]:
    """Index unused rows that are not near any expected source packet.

    Args:
        expected_timestamps: Sorted raw source timestamps for one key.
        existing_rows: Sorted persisted timestamp/value pairs for the same key.
        unused: Existing-row indexes left after near-window matching.

    Returns:
        Candidate persisted timestamps and indexes grouped by exact decoded value.
    """

    candidates_by_value: dict[float, list[_IndexedTimestamp]] = {}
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
        candidates_by_value.setdefault(existing_value, []).append((existing_timestamp, index))
    for candidates in candidates_by_value.values():
        candidates.sort()
    return candidates_by_value


def _match_delayed_rows(
    expected_rows: list[_TimestampedValue],
    candidates_by_value: Mapping[float, list[_IndexedTimestamp]],
    *,
    unused: set[int],
    matched: set[int],
) -> None:
    """Consume bounded exact-value candidates for source packets still unmatched.

    Args:
        expected_rows: Sorted decoded source timestamp/value pairs for one key.
        candidates_by_value: Delayed candidates grouped by exact decoded value.
        unused: Existing-row indexes still available for matching. Updated in place.
        matched: Source timestamps already represented by existing rows. Updated in place.
    """

    for expected_timestamp, expected_value in expected_rows:
        if expected_timestamp in matched:
            continue
        value_candidates = candidates_by_value.get(expected_value, [])
        candidate_timestamps = [timestamp for timestamp, _index in value_candidates]
        nearest_position = _nearest_unused_index(
            candidate_timestamps,
            {
                position
                for position, (_timestamp, index) in enumerate(value_candidates)
                if index in unused
            },
            target=expected_timestamp,
            tolerance=LEGACY_DELAY_TOLERANCE_MS,
        )
        if nearest_position is not None:
            unused.remove(value_candidates[nearest_position][1])
            matched.add(expected_timestamp)


def matched_legacy_timestamps(
    raw_rows: Iterable[Mapping[str, Any]],
    existing_payload: Mapping[str, list[dict[str, Any]]],
) -> dict[str, set[int]]:
    """Match shifted legacy telemetry to retained raw packets without changing values.

    A nearby persisted row counts as present regardless of its value. An unused row that is
    not near any raw packet may count as a delayed write only when its value exactly matches an
    unmatched decoded measurement. Each persisted row can represent at most one source packet.

    Args:
        raw_rows: Raw packets covering the reconciliation interval plus tolerance padding.
        existing_payload: Existing target telemetry covering the same padded interval.

    Returns:
        Raw packet timestamps already represented by each shifted legacy key.
    """

    expected_by_key = _expected_rows_by_key(raw_rows)
    matched_by_key: dict[str, set[int]] = {}
    for key, expected_rows in expected_by_key.items():
        expected_rows.sort()
        existing_rows = _valid_existing_rows(existing_payload.get(key, []))
        matched, unused = _match_nearby_rows(expected_rows, existing_rows)
        expected_timestamps = [timestamp for timestamp, _value in expected_rows]
        candidates_by_value = _delayed_candidates_by_value(
            expected_timestamps,
            existing_rows,
            unused,
        )
        _match_delayed_rows(
            expected_rows,
            candidates_by_value,
            unused=unused,
            matched=matched,
        )
        matched_by_key[key] = matched
    return matched_by_key


__all__ = [
    "LEGACY_DELAY_TOLERANCE_MS",
    "matched_legacy_timestamps",
]
