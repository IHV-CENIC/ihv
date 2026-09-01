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


def nonnegative_int_or_none(value: object) -> int | None:
    """Coerce an integer-compatible value when its result is non-negative.

    Args:
        value: Report, inventory, or metadata value expected to contain a count or index.

    Returns:
        The integer produced by ``int(value)`` when it is non-negative; otherwise ``None``.

    Raises:
        OverflowError: If conversion cannot represent a non-finite numeric value as an integer.
    """

    try:
        parsed = int(cast(Any, value))
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def percentage_or_zero(count: int, total: int) -> float:
    """Return a guarded one-decimal percentage for two integer counts.

    Args:
        count: Number of observations represented by the percentage.
        total: Total observation count used as the denominator.

    Returns:
        ``count / total * 100`` rounded to one decimal place, or ``0.0`` when ``total`` is not
        positive.
    """

    if total <= 0:
        return 0.0
    return round(count / total * 100, 1)


def positive_int_or_zero(value: object) -> int:
    """Coerce an integer-compatible value and clamp non-positive results to zero.

    Args:
        value: Report, inventory, or metadata value expected to contain a positive count.

    Returns:
        The integer produced by ``int(value)`` when it is positive; otherwise ``0``.

    Raises:
        OverflowError: If conversion cannot represent a non-finite numeric value as an integer.
    """

    parsed = int_or_default(value)
    return parsed if parsed > 0 else 0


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
    "nonnegative_int_or_none",
    "percentage_or_zero",
    "positive_int_or_zero",
    "positive_int_or_none",
]
