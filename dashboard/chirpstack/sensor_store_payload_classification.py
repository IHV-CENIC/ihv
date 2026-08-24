"""Classify packet-paired sensor payload values without reading either store."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
import hashlib
from typing import Any

from dashboard.chirpstack import sensor_store_payload_reads as payload_reads
from dashboard.chirpstack.sensor_store_frame_identity import FrameIdentity


_SAMPLE_LIMIT = 5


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
    equal_frames = 0
    conflicting_frames = 0
    postgres_only_scalar_frames = 0
    postgres_only_non_scalar_frames = 0
    thingsboard_only_scalar_frames = 0
    thingsboard_only_non_scalar_frames = 0
    samples: list[dict[str, Any]] = []
    matched_thingsboard_frames: set[payload_reads.FrameValueKey] = set()
    matched_postgres_frames: set[payload_reads.FrameValueKey] = set()

    for thingsboard_frame, postgres_frame in matches:
        thingsboard_key = (
            thingsboard_frame.timestamp_ms,
            thingsboard_frame.frame_counter,
        )
        postgres_key = (postgres_frame.timestamp_ms, postgres_frame.frame_counter)
        matched_thingsboard_frames.add(thingsboard_key)
        matched_postgres_frames.add(postgres_key)
        thingsboard = Counter(thingsboard_values.get(thingsboard_key, ()))
        postgres = Counter(postgres_values.get(postgres_key, ()))
        if not thingsboard and not postgres:
            continue
        if thingsboard == postgres:
            equal_frames += 1
            continue
        if thingsboard and postgres:
            conflicting_frames += 1
            category = "matched_frame_value_conflict"
        elif thingsboard:
            if any(not value.startswith("j:") for value in thingsboard):
                thingsboard_only_scalar_frames += 1
            else:
                thingsboard_only_non_scalar_frames += 1
            category = "thingsboard_only_value_on_matched_frame"
        elif any(not value.startswith("j:") for value in postgres):
            postgres_only_scalar_frames += 1
            category = "missing_thingsboard_scalar_on_matched_frame"
        else:
            postgres_only_non_scalar_frames += 1
            category = "postgres_non_scalar_not_timeseries_repairable"
        if len(samples) < _SAMPLE_LIMIT:
            samples.append(
                _sample_record(
                    category,
                    thingsboard_frame=thingsboard_frame,
                    postgres_frame=postgres_frame,
                    thingsboard=thingsboard,
                    postgres=postgres,
                )
            )

    postgres_outside = sum(
        len(values)
        for frame_key, values in postgres_values.items()
        if frame_key not in matched_postgres_frames
    )
    thingsboard_outside = sum(
        len(values)
        for frame_key, values in thingsboard_values.items()
        if frame_key not in matched_thingsboard_frames
    )

    classifications: list[str] = []
    if postgres_only_scalar_frames:
        classifications.append("missing_thingsboard_scalar_on_matched_frame")
    if postgres_only_non_scalar_frames:
        classifications.append("postgres_non_scalar_not_timeseries_repairable")
    if conflicting_frames:
        classifications.append("matched_frame_value_conflict")
    if thingsboard_only_scalar_frames or thingsboard_only_non_scalar_frames:
        classifications.append("thingsboard_only_value_on_matched_frame")
    if postgres_outside:
        classifications.append("postgres_value_without_matched_counter_frame")
    if thingsboard_outside:
        classifications.append("thingsboard_value_without_matched_counter_frame")
    aggregate_values_equal = Counter(
        value for values in thingsboard_values.values() for value in values
    ) == Counter(value for values in postgres_values.values() for value in values)
    if not classifications and not aggregate_values_equal:
        classifications.append("ambiguous_duplicate_frame_value_alignment")
    if not classifications:
        classifications.append("resolved_since_source_report")

    if conflicting_frames or "ambiguous_duplicate_frame_value_alignment" in classifications:
        repair_decision = "manual_value_review_required"
    elif postgres_only_scalar_frames and thingsboard_only_scalar_frames:
        repair_decision = "manual_bidirectional_repair_review_required"
    elif postgres_only_scalar_frames:
        repair_decision = "review_missing_thingsboard_scalar_repair"
    elif thingsboard_only_scalar_frames:
        repair_decision = "review_missing_postgres_scalar_repair"
    elif postgres_only_non_scalar_frames:
        repair_decision = "no_scalar_timeseries_repair"
    else:
        repair_decision = "no_write_needed"

    return {
        "classifications": classifications,
        "repair_decision": repair_decision,
        "matched_frame_count": len(matches),
        "equal_value_frame_count": equal_frames,
        "conflicting_value_frame_count": conflicting_frames,
        "postgres_only_scalar_frame_count": postgres_only_scalar_frames,
        "postgres_only_non_scalar_frame_count": postgres_only_non_scalar_frames,
        "thingsboard_only_value_frame_count": (
            thingsboard_only_scalar_frames + thingsboard_only_non_scalar_frames
        ),
        "thingsboard_only_scalar_frame_count": thingsboard_only_scalar_frames,
        "thingsboard_only_non_scalar_frame_count": thingsboard_only_non_scalar_frames,
        "postgres_value_count": sum(len(values) for values in postgres_values.values()),
        "thingsboard_value_count": sum(len(values) for values in thingsboard_values.values()),
        "postgres_value_without_matched_counter_count": postgres_outside,
        "thingsboard_value_without_matched_counter_count": thingsboard_outside,
        "aggregate_values_equal": aggregate_values_equal,
        "samples": samples,
    }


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
