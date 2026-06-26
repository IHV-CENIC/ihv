"""Normalize UgCS route coordinates and coverage evidence.

UgCS route exports can use either degree coordinates or radian-looking values depending on
the source. This module owns that normalization so boundary KML extraction and route-summary
CSV generation use the same coordinate rules.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import math
from pathlib import Path
from typing import TYPE_CHECKING, Any

from GIS.scripts.coordinate_parsing import format_decimal
from GIS.scripts.text_normalization import normalize_text
from GIS.scripts.ugcs_route_sources import SourcePayload

if TYPE_CHECKING:
    from map.ingestion.spatial_kml import BlockPolygons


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


@dataclass(frozen=True)
class UgcsBoundaryPolygon:
    """One polygon segment extracted from a UgCS route.

    Attributes:
        segment_index: One-based segment position from the source route.
        segment_type: UgCS segment type label used in KML metadata.
        points: Closed polygon ring normalized to decimal degrees.
    """

    segment_index: int
    segment_type: str
    points: tuple[UgcsPoint, ...]


@dataclass(frozen=True)
class UgcsRouteBoundaries:
    """Boundary polygons extracted from one route.

    Attributes:
        source_name: Source JSON filename.
        source_uri: Source JSON URI or local path.
        mission_name: UgCS mission label.
        route_name: UgCS route label.
        route_index: One-based route position from the source mission.
        polygons: Polygon-bearing route segments in source order.
    """

    source_name: str
    source_uri: str
    mission_name: str
    route_name: str
    route_index: int
    polygons: tuple[UgcsBoundaryPolygon, ...]


def extract_route_boundaries(
    source: SourcePayload,
    *,
    coordinate_unit: str = "auto",
) -> tuple[list[UgcsRouteBoundaries], list[str]]:
    """Extract polygon-bearing routes from one UgCS JSON payload.

    Args:
        source: UgCS export payload and source metadata.
        coordinate_unit: ``auto``, ``degrees``, or ``radians``. Auto mode converts
            radian-looking latitude/longitude pairs into decimal degrees.

    Returns:
        A pair of polygon-bearing route records and skipped route names.

    Raises:
        ValueError: If ``coordinate_unit`` is not one of the supported UgCS coordinate modes.
    """

    if coordinate_unit not in COORDINATE_UNITS:
        raise ValueError(f"Unsupported coordinate unit: {coordinate_unit}")

    mission = source.payload.get("mission")
    if not isinstance(mission, Mapping):
        return [], []

    mission_name = normalize_text(mission.get("name")) or Path(source.name).stem
    routes = mission.get("routes")
    if not isinstance(routes, list):
        return [], []

    extracted: list[UgcsRouteBoundaries] = []
    skipped: list[str] = []
    for route_index, route_payload in enumerate(routes, start=1):
        if not isinstance(route_payload, Mapping):
            continue
        route_name = normalize_text(route_payload.get("name")) or f"Route {route_index}"
        segments = route_payload.get("segments")
        if not isinstance(segments, list):
            skipped.append(route_name)
            continue
        polygons = _extract_route_polygons(
            segments,
            coordinate_unit=coordinate_unit,
        )
        if not polygons:
            skipped.append(route_name)
            continue
        extracted.append(
            UgcsRouteBoundaries(
                source_name=source.name,
                source_uri=source.uri,
                mission_name=mission_name,
                route_name=route_name,
                route_index=route_index,
                polygons=tuple(polygons),
            )
        )
    return extracted, skipped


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
    lat = _coerce_float(payload.get("latitude"))
    lon = _coerce_float(payload.get("longitude"))
    if lat is None or lon is None:
        return None
    lat, lon = _convert_coordinate_pair(lat, lon, coordinate_unit=coordinate_unit)
    altitude = _coerce_float(payload.get("altitude"))
    return UgcsPoint(latitude=lat, longitude=lon, altitude=altitude)


def closed_polygon_points(
    points_payload: Sequence[Any],
    *,
    coordinate_unit: str,
) -> list[UgcsPoint]:
    """Return a valid closed polygon ring from UgCS point payloads.

    Args:
        points_payload: Raw UgCS polygon point payloads.
        coordinate_unit: Coordinate unit mode passed through to ``coerce_route_point``.

    Returns:
        A closed KML-ready ring with at least four points, or an empty list when fewer than
        three valid source coordinates are available.
    """

    points: list[UgcsPoint] = []
    for payload in points_payload:
        point = coerce_route_point(payload, coordinate_unit=coordinate_unit)
        if point is not None:
            points.append(point)
    if len(points) < 3:
        return []
    if not _same_horizontal_point(points[0], points[-1]):
        points.append(points[0])
    return points


def _extract_route_polygons(
    segments: Sequence[Any],
    *,
    coordinate_unit: str,
) -> list[UgcsBoundaryPolygon]:
    """Extract all valid polygon segments from a route segment list."""

    polygons: list[UgcsBoundaryPolygon] = []
    for segment_index, segment in enumerate(segments, start=1):
        if not isinstance(segment, Mapping):
            continue
        polygon = segment.get("polygon")
        if not isinstance(polygon, Mapping):
            continue
        points_payload = polygon.get("points")
        if not isinstance(points_payload, list):
            continue
        points = closed_polygon_points(points_payload, coordinate_unit=coordinate_unit)
        if len(points) < 4:
            continue
        polygons.append(
            UgcsBoundaryPolygon(
                segment_index=segment_index,
                segment_type=normalize_text(segment.get("type")) or "Polygon",
                points=tuple(points),
            )
        )
    return polygons


def route_points_from_segments(
    segments: Sequence[Mapping[str, Any]],
    *,
    coordinate_unit: str,
) -> list[tuple[float, float]]:
    """Collect route waypoint and polygon points in ``(lon, lat)`` order.

    Args:
        segments: UgCS route segment mappings.
        coordinate_unit: Coordinate unit mode passed through to ``coerce_route_point``.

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


def route_blocks_covered(
    points: Sequence[tuple[float, float]],
    block_polygons: BlockPolygons | None,
) -> str:
    """Return route block labels from point-in-polygon evidence.

    Args:
        points: Route points in ``(lon, lat)`` order.
        block_polygons: Optional block polygon map used by spatial assignment.

    Returns:
        A semicolon-separated list of intersected block labels, or an empty string when no
        route points or block polygons are available.
    """

    if not points or not block_polygons:
        return ""
    from map.ingestion.spatial_assignment import assign_points_to_block

    assignment = assign_points_to_block(points, block_polygons)
    counts = assignment.get("block_counts")
    if not isinstance(counts, Mapping):
        return ""
    return "; ".join(str(name) for name in counts if name)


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
        first.longitude, second.longitude, abs_tol=1e-10
    )


__all__ = [
    "COORDINATE_UNITS",
    "UgcsBoundaryPolygon",
    "UgcsPoint",
    "UgcsRouteBoundaries",
    "closed_polygon_points",
    "coerce_route_point",
    "extract_route_boundaries",
    "route_blocks_covered",
    "route_points_from_segments",
]
