"""Validate and normalize primitive values shared by PurpleAir telemetry boundaries."""

from __future__ import annotations

import math


def required_nonnegative_integer(value: object, *, error_message: str) -> int:
    """Return a strict non-negative integer or raise a caller-specific error.

    Args:
        value: Candidate source timestamp or canonical sink timestamp.
        error_message: Boundary-specific diagnostic used when validation fails.

    Returns:
        The original integer when it is non-boolean and non-negative.

    Raises:
        ValueError: If ``value`` is a boolean, non-integer, or negative integer.
    """

    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(error_message)
    return value


def finite_number(value: object) -> int | float | None:
    """Return a finite non-boolean number or ``None`` for an unusable sample field.

    Args:
        value: Candidate telemetry value.

    Returns:
        The original finite integer or float, otherwise ``None``.
    """

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    return value


__all__ = ["finite_number", "required_nonnegative_integer"]
