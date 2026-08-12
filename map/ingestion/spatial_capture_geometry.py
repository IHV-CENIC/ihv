"""Build and read capture geometry from bounded GPS evidence."""

from __future__ import annotations

from collections.abc import Mapping as _Mapping
from collections.abc import Sequence as _Sequence
from typing import Any as _Any

from map.ingestion.spatial_footprint_geometry import (
    convex_footprint_polygon as _convex_footprint_polygon,
)
from map.ingestion.spatial_points import (
    Coordinate as _Coordinate,
    valid_tagged_lon_lat_points as _valid_tagged_lon_lat_points,
)


def build_capture_geometry(
    sidecar_points: _Sequence[_Coordinate],
    embedded_points: _Sequence[_Coordinate],
) -> dict[str, _Any] | None:
    """Build dataset-facing geometry from bounded sidecar and embedded GPS samples.

    Args:
        sidecar_points: Ordered longitude/latitude points parsed from sidecars.
        embedded_points: Ordered longitude/latitude points extracted from media.

    Returns:
        Capture path or point geometry, optional footprint, source summary, and bounds; or
        ``None`` when no valid GPS points remain.
    """

    source_points = [("sidecar_gps", point) for point in sidecar_points] + [
        ("embedded_gps", point) for point in embedded_points
    ]
    valid = _valid_tagged_lon_lat_points(source_points)
    if not valid:
        return None

    points = [point for _, point in valid]
    path_points = _dedupe_consecutive(points)
    bbox = _bbox(points)
    geometry: dict[str, _Any] = {
        "bbox": list(bbox),
        "geometry_source": _geometry_source([source for source, _ in valid]),
        "point_count": len(points),
        "sources": sorted({source for source, _ in valid}),
    }
    if len(path_points) == 1:
        geometry["point"] = {
            "type": "Point",
            "coordinates": _position(path_points[0]),
        }
    else:
        geometry["capture_path"] = {
            "type": "LineString",
            "coordinates": [_position(point) for point in path_points],
        }
    footprint = _convex_footprint_polygon(points)
    if footprint is not None:
        geometry["footprint"] = footprint
    return geometry


def points_from_capture_geometry(value: _Any) -> list[_Coordinate]:
    """Extract assignment-ready GPS points from a capture geometry payload.

    Args:
        value: Capture geometry payload produced by :func:`build_capture_geometry`.

    Returns:
        Longitude/latitude points from the capture path or single point geometry,
        preserving coordinate order. Unsupported or missing geometry returns an empty list.
    """

    if not isinstance(value, _Mapping):
        return []
    path = value.get("capture_path")
    if isinstance(path, _Mapping):
        return _coordinates(path.get("coordinates"))
    point = value.get("point")
    if isinstance(point, _Mapping):
        return _coordinates([point.get("coordinates")])
    return []


def _bbox(
    points: _Sequence[_Coordinate],
) -> tuple[float, float, float, float]:
    """Return the minimum bounding box for capture points."""

    lons = [point[0] for point in points]
    lats = [point[1] for point in points]
    return min(lons), min(lats), max(lons), max(lats)


def _dedupe_consecutive(points: _Sequence[_Coordinate]) -> list[_Coordinate]:
    """Collapse only adjacent duplicate capture points."""

    deduped: list[_Coordinate] = []
    for point in points:
        if not deduped or point != deduped[-1]:
            deduped.append(point)
    return deduped


def _coordinates(value: _Any) -> list[_Coordinate]:
    """Normalize a GeoJSON coordinate sequence for assignment consumers."""

    points: list[_Coordinate] = []
    if not isinstance(value, _Sequence) or isinstance(value, str):
        return points
    for item in value:
        if not isinstance(item, _Sequence) or isinstance(item, str) or len(item) < 2:
            continue
        lon, lat = item[:2]
        points.append((float(lon), float(lat)))
    return points


def _geometry_source(sources: _Sequence[str]) -> str:
    """Return the sole GPS source or the mixed-source label."""

    unique = sorted(set(sources))
    if len(unique) == 1:
        return unique[0]
    return "mixed_gps"


def _position(point: _Coordinate) -> list[float]:
    """Serialize one coordinate tuple as a GeoJSON position."""

    return [point[0], point[1]]


__all__ = ["build_capture_geometry", "points_from_capture_geometry"]
