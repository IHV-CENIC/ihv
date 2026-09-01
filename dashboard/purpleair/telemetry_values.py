"""Validate and normalize primitive values shared by PurpleAir telemetry boundaries."""

from __future__ import annotations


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


__all__ = ["required_nonnegative_integer"]
