"""Extract polygon-bearing route boundaries from normalized UgCS mission data.

Coordinate parsing belongs to :mod:`GIS.scripts.ugcs_route_points`; this module turns those
points into route-level polygon records for the KML exporter and its shared output planner.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from GIS.scripts.ugcs_route_points import (
    COORDINATE_UNITS,
    UgcsPoint,
    closed_polygon_points,
)
from GIS.scripts.ugcs_route_sources import SourcePayload
from common.values.text_values import collapsed_text as _collapsed_text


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

    mission_name = _collapsed_text(mission.get("name")) or Path(source.name).stem
    routes = mission.get("routes")
    if not isinstance(routes, list):
        return [], []

    extracted: list[UgcsRouteBoundaries] = []
    skipped: list[str] = []
    for route_index, route_payload in enumerate(routes, start=1):
        if not isinstance(route_payload, Mapping):
            continue
        route_name = _collapsed_text(route_payload.get("name")) or f"Route {route_index}"
        segments = route_payload.get("segments")
        if not isinstance(segments, list):
            skipped.append(route_name)
            continue
        polygons = _extract_route_polygons(segments, coordinate_unit=coordinate_unit)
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
                segment_type=_collapsed_text(segment.get("type")) or "Polygon",
                points=tuple(points),
            )
        )
    return polygons


__all__ = ["UgcsBoundaryPolygon", "UgcsRouteBoundaries", "extract_route_boundaries"]
