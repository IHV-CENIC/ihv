"""Normalize individual altitude values and preserve their source provenance.

Sidecar and ExifTool parsers create ``AltitudeSample`` values through this
module. Summary aggregation and route-boundary policy consume the normalized
value/reference contract from their own direct owners.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from common.values.numeric_values import finite_float
from common.values.text_values import ascii_alphanumeric_key as _ascii_alphanumeric_key
from common.values.text_values import optional_stripped_text as _optional_stripped_text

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
    if isinstance(value, (int, float)):
        return finite_float(value)
    match = _NUMBER_RE.search(str(value).strip())
    if not match:
        return None
    return finite_float(match.group(0))


def altitude_reference_for_tag(tag: Any) -> str | None:
    """Return the normalized height reference implied by a raw source tag.

    Args:
        tag: Source-specific altitude-field name.

    Returns:
        A known reference class, or ``None`` for an unrecognized tag.
    """
    normalized = _ascii_alphanumeric_key(tag)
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
        tag: Optional source-specific field name; blank tags become ``None``.
        reference: Optional explicit height reference that overrides tag inference.

    Returns:
        A normalized sample, or ``None`` when ``value`` is not a finite altitude.
    """
    altitude = coerce_altitude_m(value)
    if altitude is None:
        return None
    normalized_tag = _optional_stripped_text(tag)
    normalized_reference = _optional_stripped_text(reference)
    return AltitudeSample(
        altitude_m=altitude,
        tag=normalized_tag,
        reference=(
            normalized_reference.lower()
            if normalized_reference
            else altitude_reference_for_tag(tag)
        ),
    )


def coerce_altitude_samples(samples: Sequence[Any] | None) -> list[AltitudeSample]:
    """Return valid altitude samples from direct, mapping, and tuple input forms.

    Args:
        samples: Values, mappings, tuples, or existing ``AltitudeSample`` objects.

    Returns:
        Valid samples in the supplied order, omitting invalid values and retaining existing
        sample objects.
    """
    parsed: list[AltitudeSample] = []
    for sample in samples or []:
        item: AltitudeSample | None
        if isinstance(sample, AltitudeSample):
            item = sample
        elif isinstance(sample, Mapping):
            item = altitude_sample(
                sample.get("altitude_m", sample.get("value", sample.get("altitude"))),
                tag=sample.get("tag") or sample.get("altitude_tag"),
                reference=sample.get("reference") or sample.get("altitude_reference"),
            )
        elif isinstance(sample, Sequence) and not isinstance(sample, (str, bytes)):
            value = sample[0] if len(sample) > 0 else None
            tag = sample[1] if len(sample) > 1 else None
            reference = sample[2] if len(sample) > 2 else None
            item = altitude_sample(value, tag=tag, reference=reference)
        else:
            item = altitude_sample(sample)
        if item is not None:
            parsed.append(item)
    return parsed


__all__ = [
    "ELLIPSOID_ALTITUDE_REFERENCE",
    "RELATIVE_ALTITUDE_REFERENCE",
    "AltitudeSample",
    "altitude_reference_for_tag",
    "altitude_sample",
    "coerce_altitude_m",
    "coerce_altitude_samples",
]
