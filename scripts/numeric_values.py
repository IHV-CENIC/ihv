"""Normalize finite floating-point values across repository source adapters."""

from __future__ import annotations

import math
from typing import Any, cast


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


__all__ = ["finite_float"]
