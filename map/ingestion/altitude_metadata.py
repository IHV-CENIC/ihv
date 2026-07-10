"""Altitude parsing and aggregation helpers for map ingestion metadata."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from collections import Counter
from dataclasses import dataclass
from typing import Any

_NUMBER_RE = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)")
RELATIVE_ALTITUDE_REFERENCE = "relative"
ELLIPSOID_ALTITUDE_REFERENCE = "ellipsoid"


@dataclass(frozen=True)
class AltitudeSample:
    """One parsed altitude sample plus optional source-tag provenance."""

    altitude_m: float
    tag: str | None = None
    reference: str | None = None


def coerce_altitude_m(value: Any) -> float | None:
    """Return a finite altitude in meters from numeric or tagged text values."""

    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        altitude = float(value)
        return altitude if math.isfinite(altitude) else None
    match = _NUMBER_RE.search(str(value).strip())
    if not match:
        return None
    try:
        altitude = float(match.group(0))
    except ValueError:
        return None
    return altitude if math.isfinite(altitude) else None


def coerce_altitudes_m(values: Sequence[Any] | None) -> list[float]:
    """Return valid altitude values from a sequence."""

    altitudes: list[float] = []
    for value in values or []:
        altitude = coerce_altitude_m(value)
        if altitude is not None:
            altitudes.append(altitude)
    return altitudes


def altitude_summary(values: Sequence[Any] | None) -> dict[str, Any]:
    """Summarize altitude samples in meters."""

    altitudes = coerce_altitudes_m(values)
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


def altitude_sample(
    value: Any,
    *,
    tag: str | None = None,
    reference: str | None = None,
) -> AltitudeSample | None:
    """Return one altitude sample with optional source-tag provenance."""

    altitude = coerce_altitude_m(value)
    if altitude is None:
        return None
    return AltitudeSample(
        altitude_m=altitude,
        tag=str(tag).strip() if tag is not None and str(tag).strip() else None,
        reference=(
            str(reference).strip().lower()
            if reference is not None and str(reference).strip()
            else altitude_reference_for_tag(tag)
        ),
    )


def altitude_summary_from_samples(samples: Sequence[Any] | None) -> dict[str, Any]:
    """Summarize altitude samples, preserving selected tag/reference counts."""

    parsed_samples = coerce_altitude_samples(samples)
    summary = altitude_summary([sample.altitude_m for sample in parsed_samples])
    if not summary:
        return {}
    summary.update(_altitude_provenance_summary(parsed_samples))
    return summary


def coerce_altitude_samples(samples: Sequence[Any] | None) -> list[AltitudeSample]:
    """Return valid altitude samples from dicts, tuples, or ``AltitudeSample`` values."""

    parsed: list[AltitudeSample] = []
    for sample in samples or []:
        if isinstance(sample, AltitudeSample):
            parsed.append(sample)
            continue
        if isinstance(sample, Mapping):
            item = altitude_sample(
                sample.get("altitude_m", sample.get("value", sample.get("altitude"))),
                tag=sample.get("tag") or sample.get("altitude_tag"),
                reference=sample.get("reference") or sample.get("altitude_reference"),
            )
            if item is not None:
                parsed.append(item)
            continue
        if isinstance(sample, Sequence) and not isinstance(sample, (str, bytes)):
            value = sample[0] if len(sample) > 0 else None
            tag = sample[1] if len(sample) > 1 else None
            reference = sample[2] if len(sample) > 2 else None
            item = altitude_sample(value, tag=tag, reference=reference)
            if item is not None:
                parsed.append(item)
            continue
        item = altitude_sample(sample)
        if item is not None:
            parsed.append(item)
    return parsed


def aggregate_altitude_summaries(
    records: Sequence[Mapping[str, Any]],
    *,
    altitude_source: str,
) -> dict[str, Any]:
    """Aggregate file-level altitude summaries into one weighted set summary."""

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
        average = coerce_altitude_m(record.get("average_altitude_m"))
        if sample_count <= 0 or average is None:
            continue
        count += sample_count
        weighted_sum += average * sample_count
        record_min = _altitude_or_default(record.get("min_altitude_m"), average)
        record_max = _altitude_or_default(record.get("max_altitude_m"), average)
        min_altitude = (
            record_min if min_altitude is None else min(min_altitude, record_min)
        )
        max_altitude = (
            record_max if max_altitude is None else max(max_altitude, record_max)
        )
        if first_altitude is None:
            first_altitude = _altitude_or_default(
                record.get("first_altitude_m"),
                average,
            )
        last_altitude = _altitude_or_default(record.get("last_altitude_m"), average)
        tag_counts.update(_string_int_counts(record.get("altitude_tag_counts")))
        reference_counts.update(
            _string_int_counts(record.get("altitude_reference_counts"))
        )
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


def altitude_reference_for_tag(tag: Any) -> str | None:
    """Return the altitude-reference class implied by a raw metadata tag."""

    normalized = _normalize_altitude_tag(tag)
    if normalized in {"relalt", "relativealt", "relativealtitude"}:
        return RELATIVE_ALTITUDE_REFERENCE
    if normalized == "ellh":
        return "ellipsoid"
    if normalized == "hmsl":
        return "msl"
    if normalized in {"gpsalt", "gpsaltitude"}:
        return "gps"
    if normalized in {"absalt", "absolutealt", "absolutealtitude"}:
        return "absolute"
    if normalized in {"ele", "elevation"}:
        return "elevation"
    if normalized in {"alt", "altitude"}:
        return "unspecified"
    return None


def has_only_relative_altitude_reference(summary: Mapping[str, Any] | None) -> bool:
    """Return whether an altitude summary is entirely relative-height evidence."""

    return has_only_altitude_reference(summary, RELATIVE_ALTITUDE_REFERENCE)


def has_only_altitude_reference(
    summary: Mapping[str, Any] | None,
    reference: str,
) -> bool:
    """Return whether an altitude summary is entirely one reference class."""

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
    """Return a parsed altitude, preserving valid zero values."""

    altitude = coerce_altitude_m(value)
    return default if altitude is None else altitude


def _int_value(value: Any) -> int:
    """Return an integer value or zero for invalid inputs."""

    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _altitude_provenance_summary(samples: Sequence[AltitudeSample]) -> dict[str, Any]:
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
    if not isinstance(value, Mapping):
        return Counter()
    counts: Counter[str] = Counter()
    for key, count in value.items():
        text = str(key).strip()
        parsed_count = _int_value(count)
        if text and parsed_count > 0:
            counts[text] += parsed_count
    return counts


def _normalize_altitude_tag(tag: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(tag or "").lower())
