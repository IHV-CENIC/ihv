"""Validate and normalize GPS coordinate values across media workflows.

Sorter sidecars, ExifTool output, and map-ingestion metadata all use this owner for the
repository-wide ``(longitude, latitude)`` contract. Format-specific parsing remains with its
source adapter.
"""

from __future__ import annotations

from typing import Any


def coerce_gps_point(lon: Any, lat: Any) -> tuple[float, float] | None:
    """Return a validated longitude/latitude pair.

    Args:
        lon: Scalar-like longitude value.
        lat: Scalar-like latitude value.

    Returns:
        A numeric ``(longitude, latitude)`` pair within geographic bounds, or ``None`` when
        either value is missing, nonnumeric, or outside those bounds.
    """
    lon_value = _coerce_float(lon)
    lat_value = _coerce_float(lat)
    if lon_value is None or lat_value is None:
        return None
    if abs(lon_value) > 180 or abs(lat_value) > 90:
        return None
    return (lon_value, lat_value)


def is_zero_gps_point(point: tuple[float, float]) -> bool:
    """Return whether a coordinate is the ``0,0`` missing-GPS sentinel.

    ExifTool emits a zero coordinate pair when embedded GPS metadata is absent. Compact and
    expanded ExifTool parsing both use this predicate so only the coordinate owner defines the
    sentinel tolerance.

    Args:
        point: Longitude/latitude coordinate pair to classify.

    Returns:
        ``True`` when both coordinate values are within the zero-coordinate tolerance.
    """
    lon, lat = point
    return abs(lon) < 1e-9 and abs(lat) < 1e-9


def coerce_nonzero_gps_point(lon: Any, lat: Any) -> tuple[float, float] | None:
    """Return a valid coordinate that is not the missing-GPS sentinel.

    Args:
        lon: Scalar-like longitude value.
        lat: Scalar-like latitude value.

    Returns:
        A valid nonzero ``(longitude, latitude)`` pair, or ``None`` for invalid, missing, or
        placeholder GPS metadata.
    """
    point = coerce_gps_point(lon, lat)
    if point is None or is_zero_gps_point(point):
        return None
    return point


def _coerce_float(value: Any) -> float | None:
    """Convert a scalar-like value to ``float`` and ignore invalid inputs."""
    if value is None:
        return None
    try:
        return float(str(value).strip())
    except ValueError:
        return None


__all__ = [
    "coerce_gps_point",
    "coerce_nonzero_gps_point",
    "is_zero_gps_point",
]
