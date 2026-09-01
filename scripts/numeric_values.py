"""Normalize finite numeric values across repository source adapters."""

from __future__ import annotations

import math
from typing import Any, cast


def finite_number(value: object) -> int | float | None:
    """Return a finite non-boolean number without changing its numeric type.

    Args:
        value: Candidate telemetry, archive, or source-adapter value.

    Returns:
        The original integer or float when it is finite and not boolean; otherwise ``None``.
    """

    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if not math.isfinite(value):
        return None
    return value


def finite_float(
    value: object,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float | None:
    """Return one finite, optionally bounded float or ``None``.

    Args:
        value: Candidate number or numeric text. Booleans are always rejected.
        minimum: Optional inclusive lower bound.
        maximum: Optional inclusive upper bound.

    Returns:
        Normalized float when conversion, finiteness, and bounds all pass; otherwise ``None``.
    """

    if isinstance(value, bool):
        return None
    try:
        normalized = float(cast(Any, value))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(normalized):
        return None
    if minimum is not None and normalized < minimum:
        return None
    if maximum is not None and normalized > maximum:
        return None
    return normalized


def exact_int(value: object) -> int | None:
    """Return a finite exact integer or ``None`` for an unusable numeric value.

    Args:
        value: Candidate number or numeric text. Booleans are always rejected.

    Returns:
        Integer value when conversion is finite and has no fractional component; otherwise
        ``None``.
    """

    normalized = finite_float(value)
    if normalized is None or not normalized.is_integer():
        return None
    return int(normalized)


def int_or_default(value: object, *, default: int = 0) -> int:
    """Coerce an integer-compatible value or return a caller-selected default.

    Args:
        value: Candidate report, metadata, or persisted-record value.
        default: Value returned when integer conversion rejects the candidate.

    Returns:
        The integer produced by ``int(value)``, including its boolean and float-truncation
        behavior, or ``default`` when conversion raises ``TypeError`` or ``ValueError``.

    Raises:
        OverflowError: If conversion cannot represent a non-finite numeric value as an integer.
    """

    try:
        return int(cast(Any, value))
    except (TypeError, ValueError):
        return default


def positive_int_or_none(value: object) -> int | None:
    """Normalize a positive integer limit while treating non-positive values as unbounded.

    Args:
        value: Integer-compatible limit; absent and false-like values select no limit.

    Returns:
        The coerced positive integer, or ``None`` when the value is zero or negative.

    Raises:
        TypeError: If ``value`` cannot be converted to an integer.
        ValueError: If ``value`` cannot be converted to an integer.
    """

    count = int(cast(Any, value) or 0)
    return count if count > 0 else None


__all__ = [
    "exact_int",
    "finite_float",
    "finite_number",
    "int_or_default",
    "positive_int_or_none",
]
