"""Normalize primitive values shared by PurpleAir telemetry formats."""

from __future__ import annotations

import math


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


__all__ = ["finite_number"]
