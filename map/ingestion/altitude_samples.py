"""Normalize individual altitude values and preserve their source provenance.

Sidecar and ExifTool parsers create ``AltitudeSample`` values through this
module. Summary aggregation and route-boundary policy consume the normalized
value/reference contract from their own direct owners.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

_NUMBER_RE = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)")

RELATIVE_ALTITUDE_REFERENCE = "relative"
ELLIPSOID_ALTITUDE_REFERENCE = "ellipsoid"


@dataclass(frozen=True)
class AltitudeSample:
    """Describe one normalized altitude value and optional metadata provenance.

    Attributes:
        altitude_m: Finite altitude in meters.
        tag: Source-specific field name, when the source exposed one.
        reference: Normalized height reference inferred from the tag or supplied
            explicitly by the source parser.
    """

    altitude_m: float
    tag: str | None = None
    reference: str | None = None


def coerce_altitude_m(value: Any) -> float | None:
    """Return one finite altitude in meters from numeric or tagged text input.

    Args:
        value: Numeric value or text containing a numeric altitude.

    Returns:
        The finite altitude in meters, or ``None`` when it cannot be parsed.
    """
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


def altitude_reference_for_tag(tag: Any) -> str | None:
    """Return the normalized height reference implied by a raw source tag.

    Args:
        tag: Source-specific altitude-field name.

    Returns:
        A known reference class, or ``None`` for an unrecognized tag.
    """
    normalized = _normalize_altitude_tag(tag)
    if normalized in {"relalt", "relativealt", "relativealtitude"}:
        return RELATIVE_ALTITUDE_REFERENCE
    if normalized == "ellh":
        return ELLIPSOID_ALTITUDE_REFERENCE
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


def altitude_sample(
    value: Any,
    *,
    tag: str | None = None,
    reference: str | None = None,
) -> AltitudeSample | None:
    """Create one altitude sample while retaining usable source provenance.

    Args:
        value: Numeric value or text containing a numeric altitude.
        tag: Optional source-specific field name.
        reference: Optional explicit height reference that overrides tag inference.

    Returns:
        A normalized sample, or ``None`` when ``value`` is not a finite altitude.
    """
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


def coerce_altitude_samples(samples: Sequence[Any] | None) -> list[AltitudeSample]:
    """Return valid altitude samples from direct, mapping, and tuple input forms.

    Args:
        samples: Values, mappings, tuples, or existing ``AltitudeSample`` objects.

    Returns:
        Valid samples in the supplied order, omitting invalid values.
    """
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


def _normalize_altitude_tag(tag: Any) -> str:
    """Normalize a raw altitude tag for reference classification."""
    return re.sub(r"[^a-z0-9]", "", str(tag or "").lower())


__all__ = [
    "ELLIPSOID_ALTITUDE_REFERENCE",
    "RELATIVE_ALTITUDE_REFERENCE",
    "AltitudeSample",
    "altitude_reference_for_tag",
    "altitude_sample",
    "coerce_altitude_m",
    "coerce_altitude_samples",
]
