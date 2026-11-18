"""Bounding-box normalization helpers shared across map-ingestion STAC paths."""

from __future__ import annotations

from typing import Any


def normalize_bbox(
    value: Any,
    *,
    validate_bounds: bool = False,
) -> tuple[float, float, float, float] | None:
    """Normalize an optional bounding-box payload.

    Args:
        value: Raw bbox payload from a record or query.
        validate_bounds: Whether to reject inverted min/max coordinates.

    Returns:
        Normalized bbox tuple, or ``None`` when no bbox was supplied.

    Raises:
        ValueError: If the bbox is not a four-number sequence or has inverted bounds when
            ``validate_bounds`` is enabled.
    """

    if value is None:
        return None
    if not isinstance(value, list | tuple) or len(value) != 4:
        raise ValueError("bbox must be null or a four-number list")
    minx, miny, maxx, maxy = (float(item) for item in value)
    bbox: tuple[float, float, float, float] = (minx, miny, maxx, maxy)
    if validate_bounds and (minx > maxx or miny > maxy):
        raise ValueError("bbox min values must be less than or equal to max values")
    return bbox
