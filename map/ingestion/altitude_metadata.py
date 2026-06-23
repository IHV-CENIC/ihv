"""Altitude parsing and aggregation helpers for map ingestion metadata."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from typing import Any

_NUMBER_RE = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)")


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
    if count <= 0:
        return {}
    return {
        "altitude_source": altitude_source,
        "altitude_count": count,
        "average_altitude_m": _round_altitude(weighted_sum / count),
        "min_altitude_m": _round_altitude(min_altitude),
        "max_altitude_m": _round_altitude(max_altitude),
        "first_altitude_m": _round_altitude(first_altitude),
        "last_altitude_m": _round_altitude(last_altitude),
    }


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
