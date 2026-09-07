"""Normalize GPS point inputs for map-ingestion spatial helpers."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, cast

Coordinate = tuple[float, float]
TaggedCoordinate = tuple[str, Coordinate]


def valid_lon_lat_point(lon: object, lat: object) -> Coordinate | None:
    """Normalize one longitude/latitude pair when it falls inside WGS-84 bounds.

    Args:
        lon: Longitude candidate.
        lat: Latitude candidate.

    Returns:
        Normalized ``(lon, lat)`` floats, or ``None`` when the point is outside valid
        longitude/latitude ranges.

    Raises:
        TypeError: If either value cannot be passed to ``float``.
        ValueError: If either value cannot be converted to ``float``.
    """
    lon_value = float(cast(Any, lon))
    lat_value = float(cast(Any, lat))
    if abs(lon_value) > 180 or abs(lat_value) > 90:
        return None
    return lon_value, lat_value


def valid_lon_lat_points(points: Iterable[Coordinate]) -> list[Coordinate]:
    """Return valid normalized longitude/latitude points from an iterable.

    Args:
        points: Candidate ``(lon, lat)`` pairs.

    Returns:
        Points inside WGS-84 longitude/latitude bounds, preserving input order.

    Raises:
        TypeError: If a point cannot be unpacked or a coordinate cannot be passed to
            ``float``.
        ValueError: If a coordinate cannot be converted to ``float``.
    """
    valid: list[Coordinate] = []
    for lon, lat in points:
        point = valid_lon_lat_point(lon, lat)
        if point is not None:
            valid.append(point)
    return valid


def valid_tagged_lon_lat_points(points: Iterable[TaggedCoordinate]) -> list[TaggedCoordinate]:
    """Return valid normalized GPS points while preserving their source labels.

    Args:
        points: ``(source_label, (lon, lat))`` pairs from sidecar or embedded GPS sources.

    Returns:
        Tagged points inside WGS-84 longitude/latitude bounds, preserving input order.

    Raises:
        TypeError: If a tagged point cannot be unpacked or a coordinate cannot be passed to
            ``float``.
        ValueError: If a coordinate cannot be converted to ``float``.
    """
    valid: list[TaggedCoordinate] = []
    for source, (lon, lat) in points:
        point = valid_lon_lat_point(lon, lat)
        if point is not None:
            valid.append((source, point))
    return valid


__all__ = [
    "Coordinate",
    "TaggedCoordinate",
    "valid_lon_lat_point",
    "valid_lon_lat_points",
    "valid_tagged_lon_lat_points",
]
