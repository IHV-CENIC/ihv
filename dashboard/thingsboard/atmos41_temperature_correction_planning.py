"""Build snapshot-verified ATMOS 41 air-temperature correction plans.

This pure owner validates completed audit artifacts, excludes ambiguous timestamp matches, and
constructs forward and inverse telemetry records. Authenticated writes and durable progress
reporting remain in :mod:`atmos41_temperature_correction_execution`.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from dashboard.thingsboard.atmos41_replay_planning import (
    DEVICE_ID as _DEVICE_ID,
    LEGACY_NEAR_TOLERANCE_MS as _LEGACY_NEAR_TOLERANCE_MS,
)


TARGET_KEY = "airTemperature"


@dataclass(frozen=True)
class _CorrectionProposal:
    """Validated values needed to construct one reversible correction.

    Attributes:
        timestamp: Stored telemetry timestamp that will be rewritten.
        expected_value: Temperature decoded from the uniquely matched raw packet.
        stored_value: Original stored temperature retained for rollback.
        classification: Audit classification included in plan summary counts.
    """

    timestamp: int
    expected_value: float
    stored_value: float
    classification: str


def _finite_number(value: object, *, field: str, row_number: int) -> float:
    """Normalize one required finite audit value.

    Args:
        value: Audit value to convert to a float.
        field: Field label used in validation errors.
        row_number: One-based affected-row position used in validation errors.

    Returns:
        The finite normalized value.

    Raises:
        ValueError: If the value is not numeric or finite.
    """

    try:
        normalized = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"row {row_number} has invalid {field}") from error
    if not math.isfinite(normalized):
        raise ValueError(f"row {row_number} has non-finite {field}")
    return normalized


def _affected_rows(audit: Mapping[str, Any]) -> list[Any]:
    """Validate the audit envelope and return its affected rows.

    Args:
        audit: Complete output from the ATMOS air-temperature audit.

    Returns:
        The affected-row payload in snapshot order.

    Raises:
        ValueError: If the snapshot targets another device or key, is incomplete, or does not
            contain a row list.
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
    return affected_rows


def _proposal_mapping(
    row: object,
    *,
    row_number: int,
) -> tuple[Mapping[str, Any], Mapping[str, Any]] | None:
    """Return one object-shaped row and safe proposal, or an ambiguity marker.

    Args:
        row: Affected-row value from the audit snapshot.
        row_number: One-based row position used in validation errors.

    Returns:
        The row and proposal mappings, or ``None`` when the audit intentionally excluded an
        ambiguous timestamp match.

    Raises:
        ValueError: If a row or proposed correction has an invalid shape or lacks proof of a
            unique timestamp mapping.
    """

    if not isinstance(row, Mapping):
        raise ValueError(f"row {row_number} is not an object")
    proposal = row.get("proposedCorrection")
    if proposal is None:
        return None
    if not isinstance(proposal, Mapping):
        raise ValueError(f"row {row_number} proposedCorrection is not an object")
    if row.get("uniqueTimestampMapping") is not True:
        raise ValueError(f"row {row_number} correction is not uniquely timestamp-mapped")
    return row, proposal


def _proposal_timestamp(
    row: Mapping[str, Any],
    proposal: Mapping[str, Any],
    *,
    row_number: int,
) -> int:
    """Validate and return one proposal's stored timestamp.

    Args:
        row: Object-shaped affected audit row.
        proposal: Proposed correction nested in ``row``.
        row_number: One-based row position used in validation errors.

    Returns:
        The stored telemetry timestamp to rewrite.

    Raises:
        ValueError: If timestamps are malformed, disagree, exceed the allowed drift, or do not
            prove a single nearby raw packet.
    """

    raw_timestamp = row.get("rawTs")
    stored_timestamp = row.get("storedTs")
    if not isinstance(raw_timestamp, int) or not isinstance(stored_timestamp, int):
        raise ValueError(f"row {row_number} has invalid rawTs or storedTs")
    if proposal.get("ts") != stored_timestamp:
        raise ValueError(f"row {row_number} proposal timestamp does not match storedTs")
    if abs(stored_timestamp - raw_timestamp) > _LEGACY_NEAR_TOLERANCE_MS:
        raise ValueError(f"row {row_number} exceeds the timestamp tolerance")
    if row.get("nearbyRawCandidateTimestamps") != [raw_timestamp]:
        raise ValueError(f"row {row_number} does not prove one raw timestamp candidate")
    return stored_timestamp


def _proposal_values(
    row: Mapping[str, Any],
    proposal: Mapping[str, Any],
    *,
    row_number: int,
) -> tuple[float, float]:
    """Validate and return decoded and original values for one correction.

    Args:
        row: Object-shaped affected audit row.
        proposal: Proposed correction nested in ``row``.
        row_number: One-based row position used in validation errors.

    Returns:
        The expected decoded value followed by the original stored value.

    Raises:
        ValueError: If values are non-finite, the proposal differs from the decoded value, or
            the stored row is not a disagreement.
    """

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
    return expected_value, stored_value


def _correction_proposal(row: object, *, row_number: int) -> _CorrectionProposal | None:
    """Validate one affected row and return its reversible correction evidence.

    Args:
        row: Affected-row value from the audit snapshot.
        row_number: One-based row position used in validation errors.

    Returns:
        A validated correction proposal, or ``None`` for an intentionally excluded ambiguity.

    Raises:
        ValueError: If any proposed correction lacks safe timestamp, value, or classification
            evidence.
    """

    mappings = _proposal_mapping(row, row_number=row_number)
    if mappings is None:
        return None
    row_mapping, proposal = mappings
    timestamp = _proposal_timestamp(row_mapping, proposal, row_number=row_number)
    expected_value, stored_value = _proposal_values(
        row_mapping,
        proposal,
        row_number=row_number,
    )
    classification = row_mapping.get("classification")
    if not isinstance(classification, str) or not classification:
        raise ValueError(f"row {row_number} has invalid classification")
    return _CorrectionProposal(
        timestamp=timestamp,
        expected_value=expected_value,
        stored_value=stored_value,
        classification=classification,
    )


def _validate_plan_counts(
    audit: Mapping[str, Any],
    *,
    candidate_rows: int,
    excluded_ambiguous_rows: int,
) -> None:
    """Confirm that constructed plan counts match the audit summary.

    Args:
        audit: Source audit snapshot.
        candidate_rows: Number of safe proposals accepted into the plan.
        excluded_ambiguous_rows: Number of affected rows excluded as ambiguous.

    Raises:
        ValueError: If either derived count disagrees with the source snapshot.
    """

    if audit.get("uniquelyMappedDisagreements") != candidate_rows:
        raise ValueError("audit unique-disagreement count does not match safe proposals")
    if audit.get("ambiguousTimestampDisagreements") != excluded_ambiguous_rows:
        raise ValueError("audit ambiguous-disagreement count does not match exclusions")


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

    records: list[dict[str, Any]] = []
    inverse_records: list[dict[str, Any]] = []
    seen_stored_timestamps: set[int] = set()
    classification_counts: dict[str, int] = {}
    excluded_ambiguous_rows = 0

    for row_number, row in enumerate(_affected_rows(audit), start=1):
        proposal = _correction_proposal(row, row_number=row_number)
        if proposal is None:
            excluded_ambiguous_rows += 1
            continue
        if proposal.timestamp in seen_stored_timestamps:
            raise ValueError(f"duplicate proposed stored timestamp {proposal.timestamp}")
        seen_stored_timestamps.add(proposal.timestamp)
        classification_counts[proposal.classification] = (
            classification_counts.get(proposal.classification, 0) + 1
        )
        forward_value, inverse_value = (
            (proposal.stored_value, proposal.expected_value)
            if rollback
            else (proposal.expected_value, proposal.stored_value)
        )
        records.append({"ts": proposal.timestamp, "values": {TARGET_KEY: forward_value}})
        inverse_records.append(
            {"ts": proposal.timestamp, "values": {TARGET_KEY: inverse_value}}
        )

    records.sort(key=lambda record: record["ts"])
    inverse_records.sort(key=lambda record: record["ts"])
    _validate_plan_counts(
        audit,
        candidate_rows=len(records),
        excluded_ambiguous_rows=excluded_ambiguous_rows,
    )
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


__all__ = [
    "TARGET_KEY",
    "build_temperature_correction_plan",
]
