"""Audit stored ATMOS 41 air temperatures against retained raw packets.

This owner contains the one-to-one timestamp and value-classification policy used to produce a
safe correction snapshot. It composes the replay owner's bounded read windows but never writes
or deletes telemetry.
"""

from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from dashboard.thingsboard.atmos41_backfill import (
    chunk_ranges as _chunk_ranges,
    fetch_timeseries as _fetch_timeseries,
)
from dashboard.thingsboard.atmos41_replay_planning import (
    DEVICE_ID as _DEVICE_ID,
    LEGACY_DELAY_TOLERANCE_MS as _LEGACY_DELAY_TOLERANCE_MS,
    LEGACY_NEAR_TOLERANCE_MS as _LEGACY_NEAR_TOLERANCE_MS,
    RAW_KEY as _RAW_KEY,
    parse_atmos41_r0 as _parse_atmos41_r0,
)
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession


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

    expected_rows: list[tuple[int, float, str]] = []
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
        expected_rows.append((timestamp, air_temperature, raw_response))
    expected_rows.sort()
    expected_timestamps = [timestamp for timestamp, _value, _raw in expected_rows]
    expected_by_value: dict[float, list[int]] = {}
    for timestamp, value, _raw in expected_rows:
        expected_by_value.setdefault(value, []).append(timestamp)

    stored_rows: list[tuple[int, float]] = []
    for row in existing_rows:
        timestamp = row.get("ts")
        try:
            value = float(row.get("value"))
        except (TypeError, ValueError):
            continue
        if isinstance(timestamp, int) and math.isfinite(value):
            stored_rows.append((timestamp, value))
    stored_rows.sort()
    stored_timestamps = [timestamp for timestamp, _value in stored_rows]
    unused_stored_rows = set(range(len(stored_rows)))

    expected_temperature_rows = 0
    nearby_existing_rows = 0
    matching_values = 0
    disagreeing_values = 0
    proven_legacy_split_defects = 0
    unresolved_nearby_disagreements = 0
    uniquely_mapped_disagreements = 0
    ambiguous_timestamp_disagreements = 0
    residuals_matching_other_raw_values = 0
    affected_rows: list[dict[str, Any]] = []
    for raw_timestamp, expected_value, raw_response in expected_rows:
        lower = bisect_left(
            stored_timestamps,
            raw_timestamp - _LEGACY_NEAR_TOLERANCE_MS,
        )
        upper = bisect_right(
            stored_timestamps,
            raw_timestamp + _LEGACY_NEAR_TOLERANCE_MS,
        )
        candidates = (index for index in range(lower, upper) if index in unused_stored_rows)
        nearest = min(
            candidates,
            key=lambda index: abs(stored_rows[index][0] - raw_timestamp),
            default=None,
        )
        if not start_ts <= raw_timestamp <= end_ts:
            if nearest is not None:
                unused_stored_rows.remove(nearest)
            continue

        expected_temperature_rows += 1
        if nearest is None:
            continue
        unused_stored_rows.remove(nearest)
        nearby_existing_rows += 1
        stored_timestamp, stored_value = stored_rows[nearest]
        if math.isclose(stored_value, expected_value, rel_tol=0.0, abs_tol=1e-9):
            matching_values += 1
            continue
        disagreeing_values += 1
        measurements = _parse_atmos41_r0(raw_response)
        if measurements is None:
            raise AssertionError("Previously decoded ATMOS packet became invalid")
        vapor_pressure = measurements.get("vaporPressure")
        is_legacy_split_defect = (
            vapor_pressure is not None
            and expected_value <= 0
            and math.isclose(
                stored_value,
                vapor_pressure,
                rel_tol=0.0,
                abs_tol=1e-9,
            )
        )
        raw_candidate_lower = bisect_left(
            expected_timestamps,
            stored_timestamp - _LEGACY_NEAR_TOLERANCE_MS,
        )
        raw_candidate_upper = bisect_right(
            expected_timestamps,
            stored_timestamp + _LEGACY_NEAR_TOLERANCE_MS,
        )
        raw_candidate_timestamps = expected_timestamps[raw_candidate_lower:raw_candidate_upper]
        unique_timestamp_mapping = raw_candidate_timestamps == [raw_timestamp]
        if unique_timestamp_mapping:
            uniquely_mapped_disagreements += 1
        else:
            ambiguous_timestamp_disagreements += 1

        stored_value_source_timestamps = expected_by_value.get(stored_value, [])
        source_lower = bisect_left(
            stored_value_source_timestamps,
            stored_timestamp - _LEGACY_DELAY_TOLERANCE_MS,
        )
        source_upper = bisect_right(
            stored_value_source_timestamps,
            stored_timestamp + _LEGACY_DELAY_TOLERANCE_MS,
        )
        stored_value_source_timestamps = stored_value_source_timestamps[
            source_lower:source_upper
        ]
        matches_other_raw_value = any(
            timestamp != raw_timestamp for timestamp in stored_value_source_timestamps
        )
        if is_legacy_split_defect:
            proven_legacy_split_defects += 1
            classification = "legacy-plus-split-vapor-pressure"
        else:
            unresolved_nearby_disagreements += 1
            if matches_other_raw_value:
                residuals_matching_other_raw_values += 1
                classification = "unique-timestamp-stale-or-raced-value"
            else:
                classification = "unique-timestamp-unexplained-value"
        proposed_correction: dict[str, Any] | None
        if unique_timestamp_mapping:
            proposed_correction = {
                "ts": stored_timestamp,
                "value": expected_value,
            }
        else:
            classification = "ambiguous-timestamp-disagreement"
            proposed_correction = None
        affected_rows.append(
            {
                "rawTs": raw_timestamp,
                "storedTs": stored_timestamp,
                "timestampDeltaMs": stored_timestamp - raw_timestamp,
                "rawPacket": raw_response,
                "expectedAirTemperature": expected_value,
                "storedAirTemperature": stored_value,
                "rawVaporPressure": vapor_pressure,
                "classification": classification,
                "nearbyRawCandidateTimestamps": raw_candidate_timestamps,
                "uniqueTimestampMapping": unique_timestamp_mapping,
                "storedValueSourceRawTimestampsWithinTenMinutes": (
                    stored_value_source_timestamps
                ),
                "proposedCorrection": proposed_correction,
            }
        )

    return {
        "rawRows": raw_rows_in_range,
        "invalidRawRows": invalid_raw_rows,
        "temperatureUnavailableRows": temperature_unavailable_rows,
        "expectedTemperatureRows": expected_temperature_rows,
        "nearbyExistingRows": nearby_existing_rows,
        "matchingValues": matching_values,
        "disagreeingValues": disagreeing_values,
        "provenLegacySplitDefects": proven_legacy_split_defects,
        "unresolvedNearbyDisagreements": unresolved_nearby_disagreements,
        "uniquelyMappedDisagreements": uniquely_mapped_disagreements,
        "ambiguousTimestampDisagreements": ambiguous_timestamp_disagreements,
        "residualsMatchingOtherRawValues": residuals_matching_other_raw_values,
        "missingNearbyRows": expected_temperature_rows - nearby_existing_rows,
        "affectedRows": affected_rows,
    }


def audit_air_temperature_history(
    session: ThingsBoardSession,
    *,
    start_ts: int,
    end_ts: int,
    chunk_ms: int,
    report_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Audit existing nearby air-temperature values without mutating telemetry.

    Args:
        session: Authenticated ThingsBoard session.
        start_ts: First raw-packet timestamp to inspect.
        end_ts: Final raw-packet timestamp to inspect.
        chunk_ms: Maximum inclusive read-window width in milliseconds.
        report_callback: Optional durable progress callback invoked after every chunk and at
            completion or failure.

    Returns:
        JSON-compatible audit report with coverage counts and all disagreeing nearby rows.

    Raises:
        ValueError: If ``chunk_ms`` is not positive.
    """

    if chunk_ms < 1:
        raise ValueError("chunk_ms must be positive")
    report: dict[str, Any] = {
        "deviceId": _DEVICE_ID,
        "rawKey": _RAW_KEY,
        "targetKey": "airTemperature",
        "startTs": start_ts,
        "endTs": end_ts,
        "nearTimestampToleranceMs": _LEGACY_NEAR_TOLERANCE_MS,
        "chunks": 0,
        "rawRows": 0,
        "invalidRawRows": 0,
        "temperatureUnavailableRows": 0,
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
        "lastProcessedTs": start_ts - 1,
        "failedChunkStartTs": None,
        "failedChunkEndTs": None,
        "failure": None,
        "complete": False,
    }

    for chunk_start, chunk_end in _chunk_ranges(start_ts, end_ts, chunk_ms):
        try:
            padded_start = max(1, chunk_start - _LEGACY_DELAY_TOLERANCE_MS)
            padded_end = chunk_end + _LEGACY_DELAY_TOLERANCE_MS
            payload = _fetch_timeseries(
                session,
                keys=(_RAW_KEY, "airTemperature"),
                start_ts=padded_start,
                end_ts=padded_end,
                limit=5000,
            )
            chunk_report = audit_air_temperature_rows(
                payload.get(_RAW_KEY, []),
                payload.get("airTemperature", []),
                start_ts=chunk_start,
                end_ts=chunk_end,
            )
        except Exception as error:
            report["failedChunkStartTs"] = chunk_start
            report["failedChunkEndTs"] = chunk_end
            report["failure"] = f"{type(error).__name__}: {error}"
            if report_callback is not None:
                report_callback(report)
            return report

        report["chunks"] += 1
        for key in (
            "rawRows",
            "invalidRawRows",
            "temperatureUnavailableRows",
            "expectedTemperatureRows",
            "nearbyExistingRows",
            "matchingValues",
            "disagreeingValues",
            "provenLegacySplitDefects",
            "unresolvedNearbyDisagreements",
            "uniquelyMappedDisagreements",
            "ambiguousTimestampDisagreements",
            "residualsMatchingOtherRawValues",
            "missingNearbyRows",
        ):
            report[key] += chunk_report[key]
        report["affectedRows"].extend(chunk_report["affectedRows"])
        report["lastProcessedTs"] = chunk_end
        if report_callback is not None:
            report_callback(report)

    report["complete"] = True
    if report_callback is not None:
        report_callback(report)
    return report


__all__ = ["audit_air_temperature_history", "audit_air_temperature_rows"]
