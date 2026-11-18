"""Validate and normalize GPS coordinate values across media workflows.

Sorter sidecars, ExifTool output, and map-ingestion metadata all use this owner for the
repository-wide ``(longitude, latitude)`` contract. Format-specific parsing remains with its
source adapter.
"""

from __future__ import annotations

from typing import Any

from common.values.numeric_values import finite_float


def coerce_gps_point(lon: Any, lat: Any) -> tuple[float, float] | None:
    """Return a validated longitude/latitude pair.

    Args:
        lon: Scalar-like longitude value.
        lat: Scalar-like latitude value.

    Returns:
        A numeric ``(longitude, latitude)`` pair within geographic bounds, or ``None`` when
        either value is missing, nonnumeric, or outside those bounds.
    """
    lon_value = finite_float(lon, minimum=-180.0, maximum=180.0)
    lat_value = finite_float(lat, minimum=-90.0, maximum=90.0)
    if lon_value is None or lat_value is None:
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


__all__ = [
    "coerce_gps_point",
    "coerce_nonzero_gps_point",
    "is_zero_gps_point",
]
