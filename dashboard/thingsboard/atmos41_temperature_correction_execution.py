"""Execute validated ATMOS 41 air-temperature correction plans.

This authenticated transport owner applies the forward records produced by
:mod:`atmos41_temperature_correction_planning`, checkpoints bounded batch progress, and
preserves complete inverse records in every report. Snapshot interpretation remains in the
pure planning owner.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from dashboard.thingsboard.atmos41_replay_planning import DEVICE_ID as _DEVICE_ID
from dashboard.thingsboard.atmos41_temperature_correction_planning import (
    TARGET_KEY as _TARGET_KEY,
)
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession
from dashboard.thingsboard.thingsboard_telemetry_batches import (
    iter_telemetry_batches as _iter_telemetry_batches,
)
from dashboard.thingsboard.thingsboard_telemetry_writes import (
    write_batch_with_retries as _write_batch_with_retries,
)


TARGET_PATH = f"/api/plugins/telemetry/DEVICE/{_DEVICE_ID}/timeseries/ANY"


def _execution_records(
    plan: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return matching forward and inverse record lists from a validated plan.

    Args:
        plan: Output from
            :func:`atmos41_temperature_correction_planning.build_temperature_correction_plan`.

    Returns:
        Forward records followed by inverse recovery records.

    Raises:
        ValueError: If either record collection is absent, malformed, or a different length.
    """

    records = plan.get("records")
    inverse_records = plan.get("inverseRecords")
    if not isinstance(records, list) or not isinstance(inverse_records, list):
        raise ValueError("correction plan records are invalid")
    if len(records) != len(inverse_records):
        raise ValueError("correction plan and inverse record counts differ")
    return records, inverse_records


def _validate_write_policy(
    *,
    write_batch_size: int,
    max_write_attempts: int,
    write_retry_delay_seconds: float,
) -> None:
    """Validate bounded write settings before dry-run or apply execution.

    Args:
        write_batch_size: Maximum timestamp records in each request.
        max_write_attempts: Total attempts allowed for each request.
        write_retry_delay_seconds: Base exponential retry delay.

    Raises:
        ValueError: If a size or attempt count is not positive, or the delay is negative.
    """

    if write_batch_size < 1:
        raise ValueError("write_batch_size must be positive")
    if max_write_attempts < 1:
        raise ValueError("max_write_attempts must be positive")
    if write_retry_delay_seconds < 0:
        raise ValueError("write_retry_delay_seconds must not be negative")


def _initial_report(
    plan: Mapping[str, Any],
    *,
    apply: bool,
    write_batch_size: int,
    candidate_rows: int,
    inverse_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build the durable execution report before any telemetry write.

    Args:
        plan: Validated correction plan.
        apply: Whether telemetry writes are enabled.
        write_batch_size: Maximum timestamp records in each request.
        candidate_rows: Number of forward records in the plan.
        inverse_records: Complete recovery payload paired with the forward records.

    Returns:
        A mutable JSON-compatible execution report initialized as incomplete.
    """

    return {
        "deviceId": _DEVICE_ID,
        "targetKey": _TARGET_KEY,
        "apply": apply,
        "rollback": plan.get("rollback") is True,
        "candidateRows": candidate_rows,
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


def _checkpoint_report(
    report_callback: Callable[[dict[str, Any]], None] | None,
    report: dict[str, Any],
) -> None:
    """Persist one progress state when the caller supplied a report callback.

    Args:
        report_callback: Optional durable-report callback.
        report: Mutable execution state to pass to the callback.
    """

    if report_callback is not None:
        report_callback(report)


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
        plan: Output from
            :func:`atmos41_temperature_correction_planning.build_temperature_correction_plan`.
        apply: Whether to perform telemetry writes.
        write_batch_size: Maximum timestamp records in each request.
        max_write_attempts: Total attempts allowed for each request.
        write_retry_delay_seconds: Base exponential retry delay.
        report_callback: Optional callback invoked before writes and after every batch.

    Returns:
        JSON-compatible execution report, including complete inverse records for recovery.

    Raises:
        ValueError: If plan record collections or bounded write settings are invalid.
    """

    records, inverse_records = _execution_records(plan)
    _validate_write_policy(
        write_batch_size=write_batch_size,
        max_write_attempts=max_write_attempts,
        write_retry_delay_seconds=write_retry_delay_seconds,
    )
    report = _initial_report(
        plan,
        apply=apply,
        write_batch_size=write_batch_size,
        candidate_rows=len(records),
        inverse_records=inverse_records,
    )
    _checkpoint_report(report_callback, report)
    if not apply:
        report["complete"] = True
        _checkpoint_report(report_callback, report)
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
            _checkpoint_report(report_callback, report)
            return report
        report["writtenBatches"] += 1
        report["writtenRows"] += len(batch)
        _checkpoint_report(report_callback, report)

    report["complete"] = True
    _checkpoint_report(report_callback, report)
    return report


__all__ = [
    "TARGET_PATH",
    "execute_temperature_correction_plan",
]
