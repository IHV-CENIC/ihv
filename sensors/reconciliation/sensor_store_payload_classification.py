"""Classify packet-paired sensor payload values without reading either store."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
import hashlib
from typing import Any

from sensors.reconciliation import sensor_store_payload_reads as payload_reads
from sensors.reconciliation.sensor_store_frame_identity import FrameIdentity


_SAMPLE_LIMIT = 5

_NON_SCALAR_PREFIX = "j:"

_OUTCOME_CATEGORIES = {
    "conflicting": "matched_frame_value_conflict",
    "thingsboard_only_scalar": "thingsboard_only_value_on_matched_frame",
    "thingsboard_only_non_scalar": "thingsboard_only_value_on_matched_frame",
    "postgres_only_scalar": "missing_thingsboard_scalar_on_matched_frame",
    "postgres_only_non_scalar": "postgres_non_scalar_not_timeseries_repairable",
}


@dataclass
class _MatchedFrameTally:
    """Accumulate one pass over the packet-paired frames.

    Attributes:
        outcomes: Frame counts keyed by the outcome names in `_OUTCOME_CATEGORIES`,
            plus `equal` for pairs whose values already agree.
        samples: Redacted mismatch samples, bounded by `_SAMPLE_LIMIT`.
        thingsboard_frames: ThingsBoard frame keys covered by a packet pair.
        postgres_frames: PostgreSQL frame keys covered by a packet pair.
    """

    outcomes: Counter[str] = field(default_factory=Counter)
    samples: list[dict[str, Any]] = field(default_factory=list)
    thingsboard_frames: set[payload_reads.FrameValueKey] = field(default_factory=set)
    postgres_frames: set[payload_reads.FrameValueKey] = field(default_factory=set)


def classify_matched_payload_values(
    matches: Sequence[tuple[FrameIdentity, FrameIdentity]],
    *,
    thingsboard_values: payload_reads.PayloadValues,
    postgres_values: payload_reads.PayloadValues,
) -> dict[str, Any]:
    """Explain one digest mismatch against the complete packet-pair mapping.

    Args:
        matches: One-to-one ThingsBoard and PostgreSQL frame identities.
        thingsboard_values: Canonical values keyed by ThingsBoard frame identity.
        postgres_values: Canonical values keyed by PostgreSQL frame identity.

    Returns:
        Classification counts, repair policy, and bounded value fingerprints.
    """
    tally = _tally_matched_frames(
        matches,
        thingsboard_values=thingsboard_values,
        postgres_values=postgres_values,
    )
    postgres_outside = _unmatched_value_count(postgres_values, tally.postgres_frames)
    thingsboard_outside = _unmatched_value_count(thingsboard_values, tally.thingsboard_frames)
    aggregate_values_equal = _value_multiset(thingsboard_values) == _value_multiset(
        postgres_values
    )
    classifications = _classifications(
        tally,
        postgres_outside=postgres_outside,
        thingsboard_outside=thingsboard_outside,
        aggregate_values_equal=aggregate_values_equal,
    )
    outcomes = tally.outcomes

    return {
        "classifications": classifications,
        "repair_decision": _repair_decision(tally, classifications),
        "matched_frame_count": len(matches),
        "equal_value_frame_count": outcomes["equal"],
        "conflicting_value_frame_count": outcomes["conflicting"],
        "postgres_only_scalar_frame_count": outcomes["postgres_only_scalar"],
        "postgres_only_non_scalar_frame_count": outcomes["postgres_only_non_scalar"],
        "thingsboard_only_value_frame_count": (
            outcomes["thingsboard_only_scalar"] + outcomes["thingsboard_only_non_scalar"]
        ),
        "thingsboard_only_scalar_frame_count": outcomes["thingsboard_only_scalar"],
        "thingsboard_only_non_scalar_frame_count": outcomes["thingsboard_only_non_scalar"],
        "postgres_value_count": _value_count(postgres_values),
        "thingsboard_value_count": _value_count(thingsboard_values),
        "postgres_value_without_matched_counter_count": postgres_outside,
        "thingsboard_value_without_matched_counter_count": thingsboard_outside,
        "aggregate_values_equal": aggregate_values_equal,
        "samples": tally.samples,
    }


def _tally_matched_frames(
    matches: Sequence[tuple[FrameIdentity, FrameIdentity]],
    *,
    thingsboard_values: payload_reads.PayloadValues,
    postgres_values: payload_reads.PayloadValues,
) -> _MatchedFrameTally:
    """Compare every packet pair once and record its outcome and covered frames.

    Args:
        matches: One-to-one ThingsBoard and PostgreSQL frame identities.
        thingsboard_values: Canonical values keyed by ThingsBoard frame identity.
        postgres_values: Canonical values keyed by PostgreSQL frame identity.

    Returns:
        Outcome counts, covered frame keys, and up to `_SAMPLE_LIMIT` samples.
    """
    tally = _MatchedFrameTally()
    for thingsboard_frame, postgres_frame in matches:
        thingsboard_key = (
            thingsboard_frame.timestamp_ms,
            thingsboard_frame.frame_counter,
        )
        postgres_key = (postgres_frame.timestamp_ms, postgres_frame.frame_counter)
        tally.thingsboard_frames.add(thingsboard_key)
        tally.postgres_frames.add(postgres_key)
        thingsboard = Counter(thingsboard_values.get(thingsboard_key, ()))
        postgres = Counter(postgres_values.get(postgres_key, ()))
        outcome = _frame_outcome(thingsboard, postgres)
        if outcome is None:
            continue
        tally.outcomes[outcome] += 1
        category = _OUTCOME_CATEGORIES.get(outcome)
        if category is None or len(tally.samples) >= _SAMPLE_LIMIT:
            continue
        tally.samples.append(
            _sample_record(
                category,
                thingsboard_frame=thingsboard_frame,
                postgres_frame=postgres_frame,
                thingsboard=thingsboard,
                postgres=postgres,
            )
        )
    return tally


def _frame_outcome(thingsboard: Counter[str], postgres: Counter[str]) -> str | None:
    """Name how the two stores compare for one packet-paired frame.

    Args:
        thingsboard: Canonical ThingsBoard values held for the frame.
        postgres: Canonical PostgreSQL values held for the frame.

    Returns:
        An outcome name, or None when neither store holds a value for the frame.
    """
    if not thingsboard and not postgres:
        return None
    if thingsboard == postgres:
        return "equal"
    if thingsboard and postgres:
        return "conflicting"
    if thingsboard:
        if _has_scalar(thingsboard):
            return "thingsboard_only_scalar"
        return "thingsboard_only_non_scalar"
    if _has_scalar(postgres):
        return "postgres_only_scalar"
    return "postgres_only_non_scalar"


def _has_scalar(values: Counter[str]) -> bool:
    """Report whether any canonical value is a scalar rather than a JSON document."""
    return any(not value.startswith(_NON_SCALAR_PREFIX) for value in values)


def _classifications(
    tally: _MatchedFrameTally,
    *,
    postgres_outside: int,
    thingsboard_outside: int,
    aggregate_values_equal: bool,
) -> list[str]:
    """List every mismatch classification the compared frames support.

    Args:
        tally: Outcome counts from one pass over the packet pairs.
        postgres_outside: PostgreSQL values on frames outside the packet pairs.
        thingsboard_outside: ThingsBoard values on frames outside the packet pairs.
        aggregate_values_equal: Whether both stores hold the same value multiset.

    Returns:
        Classification names in report order. A pair set with no specific
        classification reports either an ambiguous alignment or a resolved mismatch.
    """
    outcomes = tally.outcomes
    classifications: list[str] = []
    if outcomes["postgres_only_scalar"]:
        classifications.append("missing_thingsboard_scalar_on_matched_frame")
    if outcomes["postgres_only_non_scalar"]:
        classifications.append("postgres_non_scalar_not_timeseries_repairable")
    if outcomes["conflicting"]:
        classifications.append("matched_frame_value_conflict")
    if outcomes["thingsboard_only_scalar"] or outcomes["thingsboard_only_non_scalar"]:
        classifications.append("thingsboard_only_value_on_matched_frame")
    if postgres_outside:
        classifications.append("postgres_value_without_matched_counter_frame")
    if thingsboard_outside:
        classifications.append("thingsboard_value_without_matched_counter_frame")
    if classifications:
        return classifications
    if not aggregate_values_equal:
        return ["ambiguous_duplicate_frame_value_alignment"]
    return ["resolved_since_source_report"]


def _repair_decision(tally: _MatchedFrameTally, classifications: Sequence[str]) -> str:
    """Choose the repair policy the classified frames allow.

    Args:
        tally: Outcome counts from one pass over the packet pairs.
        classifications: Classification names from `_classifications`.

    Returns:
        The repair decision name. Conflicting or ambiguous values always require
        manual review, and a scalar gap in both directions is never repaired blind.
    """
    outcomes = tally.outcomes
    if (
        outcomes["conflicting"]
        or "ambiguous_duplicate_frame_value_alignment" in classifications
    ):
        return "manual_value_review_required"
    if outcomes["postgres_only_scalar"] and outcomes["thingsboard_only_scalar"]:
        return "manual_bidirectional_repair_review_required"
    if outcomes["postgres_only_scalar"]:
        return "review_missing_thingsboard_scalar_repair"
    if outcomes["thingsboard_only_scalar"]:
        return "review_missing_postgres_scalar_repair"
    if outcomes["postgres_only_non_scalar"]:
        return "no_scalar_timeseries_repair"
    return "no_write_needed"


def _unmatched_value_count(
    values: payload_reads.PayloadValues,
    matched_frames: set[payload_reads.FrameValueKey],
) -> int:
    """Count canonical values held on frames outside the packet pairs."""
    return sum(
        len(frame_values)
        for frame_key, frame_values in values.items()
        if frame_key not in matched_frames
    )


def _value_count(values: payload_reads.PayloadValues) -> int:
    """Count every canonical value one store holds across all frames."""
    return sum(len(frame_values) for frame_values in values.values())


def _value_multiset(values: payload_reads.PayloadValues) -> Counter[str]:
    """Collect one store's canonical values into a frame-independent multiset."""
    return Counter(value for frame_values in values.values() for value in frame_values)


def _sample_record(
    category: str,
    *,
    thingsboard_frame: FrameIdentity,
    postgres_frame: FrameIdentity,
    thingsboard: Counter[str],
    postgres: Counter[str],
) -> dict[str, Any]:
    """Build one credential-free, value-redacted mismatch sample."""
    return {
        "category": category,
        "frame_counter": thingsboard_frame.frame_counter,
        "thingsboard_timestamp_ms": thingsboard_frame.timestamp_ms,
        "postgres_timestamp_ms": postgres_frame.timestamp_ms,
        "timestamp_delta_ms": postgres_frame.timestamp_ms - thingsboard_frame.timestamp_ms,
        "thingsboard_values": _fingerprints(thingsboard),
        "influx_postgres_values": _fingerprints(postgres),
    }


def _fingerprints(values: Counter[str]) -> list[dict[str, Any]]:
    """Represent canonical values only by stable digests, lengths, and multiplicities."""
    return [
        {
            "sha256": hashlib.sha256(value.encode("utf-8")).hexdigest(),
            "canonical_length": len(value),
            "multiplicity": count,
        }
        for value, count in sorted(values.items())
    ]


__all__ = ["classify_matched_payload_values"]
