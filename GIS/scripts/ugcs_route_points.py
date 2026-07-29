"""Normalize raw UgCS route points into reusable geographic values.

Both the route-boundary KML exporter and the route-summary CSV writer consume UgCS payloads.
This module owns their shared coordinate-unit CLI option, finite-value validation, polygon-ring
closure, and route-point collection without depending on boundary rendering or map coverage.
"""

from __future__ import annotations

import argparse
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from GIS.scripts.coordinate_parsing import format_decimal

COORDINATE_UNITS = ("auto", "degrees", "radians")


@dataclass(frozen=True)
class UgcsPoint:
    """One normalized UgCS route coordinate in decimal degrees.

    Attributes:
        latitude: Decimal-degree latitude.
        longitude: Decimal-degree longitude.
        altitude: Optional route altitude in meters.
    """

    latitude: float
    longitude: float
    altitude: float | None = None

    @property
    def lon_lat(self) -> tuple[float, float]:
        """Return the point in the ``(lon, lat)`` order used by spatial helpers."""

        return self.longitude, self.latitude

    def to_kml_coordinate(self) -> str:
        """Render the point in KML ``lon,lat,alt`` coordinate order."""

        lon = format_decimal(self.longitude)
        lat = format_decimal(self.latitude)
        if self.altitude is None:
            return f"{lon},{lat},0"
        return f"{lon},{lat},{format_decimal(self.altitude)}"


def add_coordinate_unit_argument(parser: argparse.ArgumentParser) -> None:
    """Add the shared UgCS coordinate-unit option to a CLI parser.

    Args:
        parser: Parser that owns the command-specific source and output options.
    """

    parser.add_argument(
        "--coordinate-unit",
        choices=COORDINATE_UNITS,
        default="auto",
        help="Input coordinate unit; auto converts radian-looking UgCS values to degrees.",
    )


def coerce_route_point(payload: Any, *, coordinate_unit: str) -> UgcsPoint | None:
    """Normalize one UgCS latitude/longitude payload.

    Args:
        payload: UgCS point mapping with latitude, longitude, and optional altitude values.
        coordinate_unit: ``auto``, ``degrees``, or ``radians``. Auto mode converts
            radian-looking latitude/longitude pairs into decimal degrees.

    Returns:
        A normalized point, or ``None`` when the payload is not a finite coordinate pair.
    """

    if not isinstance(payload, Mapping):
        return None
    latitude = _coerce_float(payload.get("latitude"))
    longitude = _coerce_float(payload.get("longitude"))
    if latitude is None or longitude is None:
        return None
    latitude, longitude = _convert_coordinate_pair(
        latitude,
        longitude,
        coordinate_unit=coordinate_unit,
    )
    return UgcsPoint(
        latitude=latitude,
        longitude=longitude,
        altitude=_coerce_float(payload.get("altitude")),
    )


def closed_polygon_points(
    points_payload: Sequence[Any],
    *,
    coordinate_unit: str,
) -> list[UgcsPoint]:
    """Return a valid closed polygon ring from UgCS point payloads.

    Args:
        points_payload: Raw UgCS polygon point payloads.
        coordinate_unit: Coordinate unit mode passed through to :func:`coerce_route_point`.

    Returns:
        A closed KML-ready ring with at least four points, or an empty list when fewer than
        three valid source coordinates are available.
    """

    points = [
        point
        for payload in points_payload
        if (point := coerce_route_point(payload, coordinate_unit=coordinate_unit)) is not None
    ]
    if len(points) < 3:
        return []
    if not _same_horizontal_point(points[0], points[-1]):
        points.append(points[0])
    return points


def route_points_from_segments(
    segments: Sequence[Mapping[str, Any]],
    *,
    coordinate_unit: str,
) -> list[tuple[float, float]]:
    """Collect route waypoint and polygon points in ``(lon, lat)`` order.

    Args:
        segments: UgCS route segment mappings.
        coordinate_unit: Coordinate unit mode passed through to :func:`coerce_route_point`.

    Returns:
        Normalized longitude/latitude pairs from waypoint points and polygon vertices.
    """

    points: list[tuple[float, float]] = []
    for segment in segments:
        point = coerce_route_point(segment.get("point"), coordinate_unit=coordinate_unit)
        if point is not None:
            points.append(point.lon_lat)
        polygon = segment.get("polygon")
        if not isinstance(polygon, Mapping):
            continue
        for payload in polygon.get("points") or []:
            point = coerce_route_point(payload, coordinate_unit=coordinate_unit)
            if point is not None:
                points.append(point.lon_lat)
    return points


def _coerce_float(value: Any) -> float | None:
    """Return a finite float when a payload value is numeric."""

    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _convert_coordinate_pair(
    latitude: float,
    longitude: float,
    *,
    coordinate_unit: str,
) -> tuple[float, float]:
    """Convert one coordinate pair to KML degrees."""

    if coordinate_unit == "degrees":
        return latitude, longitude
    if coordinate_unit == "radians" or _looks_like_radians(latitude, longitude):
        return math.degrees(latitude), math.degrees(longitude)
    return latitude, longitude


def _looks_like_radians(latitude: float, longitude: float) -> bool:
    """Return whether a coordinate pair is inside radian latitude/longitude bounds."""

    return abs(latitude) <= (math.pi / 2 + 1e-9) and abs(longitude) <= (math.pi + 1e-9)


def _same_horizontal_point(first: UgcsPoint, second: UgcsPoint) -> bool:
    """Return whether two points share the same lat/lon for ring closure."""

    return math.isclose(first.latitude, second.latitude, abs_tol=1e-10) and math.isclose(
        first.longitude,
        second.longitude,
        abs_tol=1e-10,
    )


__all__ = [
    "COORDINATE_UNITS",
    "UgcsPoint",
    "add_coordinate_unit_argument",
    "closed_polygon_points",
    "coerce_route_point",
    "route_points_from_segments",
]
