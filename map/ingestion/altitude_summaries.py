"""Build report-facing altitude summaries from normalized altitude samples.

This module owns provenance-aware file summaries and weighted set-level aggregation. Parsers
provide ``altitude_samples`` so reference and source-tag evidence survives into reports; the
numeric aggregation helpers remain implementation details.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion.altitude_samples import (
    RELATIVE_ALTITUDE_REFERENCE as _RELATIVE_ALTITUDE_REFERENCE,
    AltitudeSample as _AltitudeSample,
    coerce_altitude_m as _coerce_altitude_m,
    coerce_altitude_samples as _coerce_altitude_samples,
)


def _coerce_altitudes_m(values: Sequence[Any] | None) -> list[float]:
    """Return finite altitude values for internal sample aggregation.

    Args:
        values: Numeric values or text containing numeric altitudes.

    Returns:
        Valid altitude values in source order.
    """
    altitudes: list[float] = []
    for value in values or []:
        altitude = _coerce_altitude_m(value)
        if altitude is not None:
            altitudes.append(altitude)
    return altitudes


def _altitude_summary(values: Sequence[Any] | None) -> dict[str, Any]:
    """Summarize altitude values after callers normalize their samples.

    Args:
        values: Numeric values or text containing numeric altitudes.

    Returns:
        Empty mapping when no valid values exist; otherwise count, average,
        bounds, and first/last values rounded to millimeter precision.
    """
    altitudes = _coerce_altitudes_m(values)
    if not altitudes:
        return {}
    return {
        "altitude_count": len(altitudes),
        "average_altitude_m": _round_altitude(sum(altitudes) / len(altitudes)),
        "min_altitude_m": _round_altitude(min(altitudes)),
        "max_altitude_m": _round_altitude(max(altitudes)),
        "first_altitude_m": _round_altitude(altitudes[0]),
        "last_altitude_m": _round_altitude(altitudes[-1]),
    }


def altitude_summary_from_samples(samples: Sequence[Any] | None) -> dict[str, Any]:
    """Summarize altitude samples while retaining tag and reference counts.

    Args:
        samples: Values accepted by ``coerce_altitude_samples``.

    Returns:
        Empty mapping when no valid samples exist; otherwise a value summary
        augmented with selected tag and reference provenance.
    """
    parsed_samples = _coerce_altitude_samples(samples)
    summary = _altitude_summary([sample.altitude_m for sample in parsed_samples])
    if not summary:
        return {}
    summary.update(_altitude_provenance_summary(parsed_samples))
    return summary


def aggregate_altitude_summaries(
    records: Sequence[Mapping[str, Any]],
    *,
    altitude_source: str,
) -> dict[str, Any]:
    """Aggregate file-level altitude summaries into one weighted set summary.

    Args:
        records: Report records that may contain altitude summary fields.
        altitude_source: Source label for the resulting set summary.

    Returns:
        Empty mapping when no records contain usable altitude evidence;
        otherwise a weighted altitude summary with combined provenance counts.
    """
    count = 0
    weighted_sum = 0.0
    min_altitude: float | None = None
    max_altitude: float | None = None
    first_altitude: float | None = None
    last_altitude: float | None = None
    tag_counts: Counter[str] = Counter()
    reference_counts: Counter[str] = Counter()
    for record in records:
        sample_count = _int_value(record.get("altitude_count"))
        average = _coerce_altitude_m(record.get("average_altitude_m"))
        if sample_count <= 0 or average is None:
            continue
        count += sample_count
        weighted_sum += average * sample_count
        record_min = _altitude_or_default(record.get("min_altitude_m"), average)
        record_max = _altitude_or_default(record.get("max_altitude_m"), average)
        min_altitude = record_min if min_altitude is None else min(min_altitude, record_min)
        max_altitude = record_max if max_altitude is None else max(max_altitude, record_max)
        if first_altitude is None:
            first_altitude = _altitude_or_default(
                record.get("first_altitude_m"),
                average,
            )
        last_altitude = _altitude_or_default(record.get("last_altitude_m"), average)
        tag_counts.update(_string_int_counts(record.get("altitude_tag_counts")))
        reference_counts.update(_string_int_counts(record.get("altitude_reference_counts")))
    if count <= 0:
        return {}
    summary = {
        "altitude_source": altitude_source,
        "altitude_count": count,
        "average_altitude_m": _round_altitude(weighted_sum / count),
        "min_altitude_m": _round_altitude(min_altitude),
        "max_altitude_m": _round_altitude(max_altitude),
        "first_altitude_m": _round_altitude(first_altitude),
        "last_altitude_m": _round_altitude(last_altitude),
    }
    summary.update(_altitude_counts_summary(tag_counts, reference_counts))
    return summary


def has_only_relative_altitude_reference(summary: Mapping[str, Any] | None) -> bool:
    """Return whether an altitude summary contains only relative-height evidence.

    Args:
        summary: Report-facing altitude summary with reference counts.

    Returns:
        ``True`` only when every counted sample has a relative reference.
    """
    return has_only_altitude_reference(summary, _RELATIVE_ALTITUDE_REFERENCE)


def has_only_altitude_reference(
    summary: Mapping[str, Any] | None,
    reference: str,
) -> bool:
    """Return whether every altitude sample uses one requested reference class.

    Args:
        summary: Report-facing altitude summary with reference counts.
        reference: Normalized reference class to require.

    Returns:
        ``True`` when reference counts fully account for the altitude count and
        all samples use ``reference``.
    """
    if not isinstance(summary, Mapping):
        return False
    counts = _string_int_counts(summary.get("altitude_reference_counts"))
    if counts:
        total_reference_count = sum(counts.values())
        altitude_count = _int_value(summary.get("altitude_count"))
        return (
            set(counts) == {reference}
            and altitude_count > 0
            and total_reference_count == altitude_count
        )
    return False


def _round_altitude(value: float | None) -> float | None:
    """Round altitude values without hiding meaningful centimeter-scale data."""
    return None if value is None else round(value, 3)


def _altitude_or_default(value: Any, default: float) -> float:
    """Return a parsed altitude while preserving valid zero values."""
    altitude = _coerce_altitude_m(value)
    return default if altitude is None else altitude


def _int_value(value: Any) -> int:
    """Return an integer value or zero for invalid inputs."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _altitude_provenance_summary(samples: Sequence[_AltitudeSample]) -> dict[str, Any]:
    """Count non-empty source tags and references from parsed altitude samples."""
    tag_counts = Counter(
        sample.tag for sample in samples if sample.tag is not None and sample.tag
    )
    reference_counts = Counter(
        sample.reference
        for sample in samples
        if sample.reference is not None and sample.reference
    )
    return _altitude_counts_summary(tag_counts, reference_counts)


def _altitude_counts_summary(
    tag_counts: Counter[str],
    reference_counts: Counter[str],
) -> dict[str, Any]:
    """Serialize populated provenance counters in stable key order."""
    summary: dict[str, Any] = {}
    if tag_counts:
        summary["altitude_tag_counts"] = dict(sorted(tag_counts.items()))
    if reference_counts:
        summary["altitude_reference_counts"] = dict(sorted(reference_counts.items()))
        summary["altitude_reference"] = (
            next(iter(reference_counts)) if len(reference_counts) == 1 else "mixed"
        )
    return summary


def _string_int_counts(value: Any) -> Counter[str]:
    """Normalize a mapping into positive string-to-integer counts."""
    if not isinstance(value, Mapping):
        return Counter()
    counts: Counter[str] = Counter()
    for key, count in value.items():
        text = str(key).strip()
        parsed_count = _int_value(count)
        if text and parsed_count > 0:
            counts[text] += parsed_count
    return counts


__all__ = [
    "aggregate_altitude_summaries",
    "altitude_summary_from_samples",
    "has_only_altitude_reference",
    "has_only_relative_altitude_reference",
]
