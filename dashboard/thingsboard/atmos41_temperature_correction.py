"""Plan, apply, and roll back snapshot-verified ATMOS 41 temperature corrections.

The read-only temperature audit owns source-to-stored matching. This module accepts only a
complete audit whose proposed rows prove a unique raw-packet mapping, preserves the original
stored values as rollback records, and writes bounded batches through the shared ThingsBoard
transport.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from typing import Any

from dashboard.thingsboard.atmos41_replay_planning import (
    DEVICE_ID as _DEVICE_ID,
    LEGACY_NEAR_TOLERANCE_MS as _LEGACY_NEAR_TOLERANCE_MS,
)
from dashboard.thingsboard.thingsboard_telemetry_batches import (
    iter_telemetry_batches as _iter_telemetry_batches,
)
from dashboard.thingsboard.thingsboard_telemetry_writes import (
    write_batch_with_retries as _write_batch_with_retries,
)
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession


TARGET_KEY = "airTemperature"
TARGET_PATH = f"/api/plugins/telemetry/DEVICE/{_DEVICE_ID}/timeseries/ANY"


def _finite_number(value: object, *, field: str, row_number: int) -> float:
    """Normalize one required finite audit value."""

    try:
        normalized = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"row {row_number} has invalid {field}") from error
    if not math.isfinite(normalized):
        raise ValueError(f"row {row_number} has non-finite {field}")
    return normalized


def build_temperature_correction_plan(
    audit: Mapping[str, Any],
    *,
    rollback: bool = False,
) -> dict[str, Any]:
    """Validate a complete audit and build forward or rollback write records.

    Args:
        audit: Complete output from the ATMOS air-temperature audit.
        rollback: Restore snapshot values instead of applying decoded values.

    Returns:
        Validated correction records, inverse records, and classification counts.

    Raises:
        ValueError: If the audit is incomplete, inconsistent, or contains an unsafe proposal.
    """

    if audit.get("deviceId") != _DEVICE_ID:
        raise ValueError("audit deviceId does not match the ATMOS 41 device")
    if audit.get("targetKey") != TARGET_KEY:
        raise ValueError("audit targetKey is not airTemperature")
    if audit.get("complete") is not True or audit.get("failure") is not None:
        raise ValueError("audit must be complete and failure-free")

    affected_rows = audit.get("affectedRows")
    if not isinstance(affected_rows, list):
        raise ValueError("audit affectedRows must be a list")

    records: list[dict[str, Any]] = []
    inverse_records: list[dict[str, Any]] = []
    seen_stored_timestamps: set[int] = set()
    classification_counts: dict[str, int] = {}
    excluded_ambiguous_rows = 0

    for row_number, row in enumerate(affected_rows, start=1):
        if not isinstance(row, Mapping):
            raise ValueError(f"row {row_number} is not an object")
        proposal = row.get("proposedCorrection")
        if proposal is None:
            excluded_ambiguous_rows += 1
            continue
        if not isinstance(proposal, Mapping):
            raise ValueError(f"row {row_number} proposedCorrection is not an object")
        if row.get("uniqueTimestampMapping") is not True:
            raise ValueError(f"row {row_number} correction is not uniquely timestamp-mapped")

        raw_timestamp = row.get("rawTs")
        stored_timestamp = row.get("storedTs")
        proposal_timestamp = proposal.get("ts")
        if not isinstance(raw_timestamp, int) or not isinstance(stored_timestamp, int):
            raise ValueError(f"row {row_number} has invalid rawTs or storedTs")
        if proposal_timestamp != stored_timestamp:
            raise ValueError(f"row {row_number} proposal timestamp does not match storedTs")
        if abs(stored_timestamp - raw_timestamp) > _LEGACY_NEAR_TOLERANCE_MS:
            raise ValueError(f"row {row_number} exceeds the timestamp tolerance")
        candidates = row.get("nearbyRawCandidateTimestamps")
        if candidates != [raw_timestamp]:
            raise ValueError(f"row {row_number} does not prove one raw timestamp candidate")
        if stored_timestamp in seen_stored_timestamps:
            raise ValueError(f"duplicate proposed stored timestamp {stored_timestamp}")
        seen_stored_timestamps.add(stored_timestamp)

        expected_value = _finite_number(
            row.get("expectedAirTemperature"),
            field="expectedAirTemperature",
            row_number=row_number,
        )
        stored_value = _finite_number(
            row.get("storedAirTemperature"),
            field="storedAirTemperature",
            row_number=row_number,
        )
        proposal_value = _finite_number(
            proposal.get("value"),
            field="proposedCorrection.value",
            row_number=row_number,
        )
        if proposal_value != expected_value:
            raise ValueError(f"row {row_number} proposal value does not match decoded value")
        if stored_value == expected_value:
            raise ValueError(f"row {row_number} is not a disagreement")

        classification = row.get("classification")
        if not isinstance(classification, str) or not classification:
            raise ValueError(f"row {row_number} has invalid classification")
        classification_counts[classification] = (
            classification_counts.get(classification, 0) + 1
        )

        forward_value, inverse_value = (
            (stored_value, expected_value) if rollback else (expected_value, stored_value)
        )
        records.append({"ts": stored_timestamp, "values": {TARGET_KEY: forward_value}})
        inverse_records.append({"ts": stored_timestamp, "values": {TARGET_KEY: inverse_value}})

    records.sort(key=lambda record: record["ts"])
    inverse_records.sort(key=lambda record: record["ts"])
    expected_candidates = audit.get("uniquelyMappedDisagreements")
    if expected_candidates != len(records):
        raise ValueError("audit unique-disagreement count does not match safe proposals")
    expected_ambiguous = audit.get("ambiguousTimestampDisagreements")
    if expected_ambiguous != excluded_ambiguous_rows:
        raise ValueError("audit ambiguous-disagreement count does not match exclusions")

    return {
        "deviceId": _DEVICE_ID,
        "targetKey": TARGET_KEY,
        "rollback": rollback,
        "candidateRows": len(records),
        "excludedAmbiguousRows": excluded_ambiguous_rows,
        "classificationCounts": classification_counts,
        "records": records,
        "inverseRecords": inverse_records,
    }


def execute_temperature_correction_plan(
    session: ThingsBoardSession,
    plan: Mapping[str, Any],
    *,
    apply: bool,
    write_batch_size: int,
    max_write_attempts: int,
    write_retry_delay_seconds: float,
    report_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Dry-run or write one validated correction plan with durable progress.

    Args:
        session: Authenticated ThingsBoard session.
        plan: Output from :func:`build_temperature_correction_plan`.
        apply: Whether to perform telemetry writes.
        write_batch_size: Maximum timestamp records in each request.
        max_write_attempts: Total attempts allowed for each request.
        write_retry_delay_seconds: Base exponential retry delay.
        report_callback: Optional callback invoked before writes and after every batch.

    Returns:
        JSON-compatible execution report, including complete inverse records for recovery.
    """

    records = plan.get("records")
    inverse_records = plan.get("inverseRecords")
    if not isinstance(records, list) or not isinstance(inverse_records, list):
        raise ValueError("correction plan records are invalid")
    if len(records) != len(inverse_records):
        raise ValueError("correction plan and inverse record counts differ")
    if write_batch_size < 1:
        raise ValueError("write_batch_size must be positive")
    if max_write_attempts < 1:
        raise ValueError("max_write_attempts must be positive")
    if write_retry_delay_seconds < 0:
        raise ValueError("write_retry_delay_seconds must not be negative")

    report: dict[str, Any] = {
        "deviceId": _DEVICE_ID,
        "targetKey": TARGET_KEY,
        "apply": apply,
        "rollback": plan.get("rollback") is True,
        "candidateRows": len(records),
        "excludedAmbiguousRows": plan.get("excludedAmbiguousRows"),
        "classificationCounts": plan.get("classificationCounts"),
        "writeBatchSize": write_batch_size,
        "writtenBatches": 0,
        "writtenRows": 0,
        "writeRetries": 0,
        "failure": None,
        "complete": False,
        "inverseRecords": inverse_records,
    }
    if report_callback is not None:
        report_callback(report)
    if not apply:
        report["complete"] = True
        if report_callback is not None:
            report_callback(report)
        return report

    for batch in _iter_telemetry_batches(records, write_batch_size):
        retries, failure = _write_batch_with_retries(
            session,
            path=TARGET_PATH,
            batch=batch,
            max_attempts=max_write_attempts,
            retry_delay_seconds=write_retry_delay_seconds,
        )
        report["writeRetries"] += retries
        if failure is not None:
            report["failure"] = failure
            if report_callback is not None:
                report_callback(report)
            return report
        report["writtenBatches"] += 1
        report["writtenRows"] += len(batch)
        if report_callback is not None:
            report_callback(report)

    report["complete"] = True
    if report_callback is not None:
        report_callback(report)
    return report


__all__ = [
    "TARGET_KEY",
    "TARGET_PATH",
    "build_temperature_correction_plan",
    "execute_temperature_correction_plan",
]
