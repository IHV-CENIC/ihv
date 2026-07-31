"""Audit stored ATMOS 41 air temperatures across bounded ThingsBoard windows.

This read-only owner composes authenticated telemetry reads with the pure row-matching policy,
aggregates checkpoint reports, and never writes or deletes telemetry.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dashboard.thingsboard.atmos41_replay_planning import (
    DEVICE_ID as _DEVICE_ID,
    LEGACY_DELAY_TOLERANCE_MS as _LEGACY_DELAY_TOLERANCE_MS,
    LEGACY_NEAR_TOLERANCE_MS as _LEGACY_NEAR_TOLERANCE_MS,
    RAW_KEY as _RAW_KEY,
)
from dashboard.thingsboard.atmos41_temperature_matching import (
    audit_air_temperature_rows as _audit_air_temperature_rows,
)
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession
from dashboard.thingsboard.thingsboard_telemetry_reads import (
    fetch_timeseries_rows as _fetch_timeseries,
    inclusive_time_ranges as _inclusive_time_ranges,
)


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

    for chunk_start, chunk_end in _inclusive_time_ranges(start_ts, end_ts, chunk_ms):
        try:
            padded_start = max(1, chunk_start - _LEGACY_DELAY_TOLERANCE_MS)
            padded_end = chunk_end + _LEGACY_DELAY_TOLERANCE_MS
            payload = _fetch_timeseries(
                session,
                device_id=_DEVICE_ID,
                keys=(_RAW_KEY, "airTemperature"),
                start_ts=padded_start,
                end_ts=padded_end,
                limit=5000,
            )
            chunk_report = _audit_air_temperature_rows(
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


__all__ = ["audit_air_temperature_history"]
