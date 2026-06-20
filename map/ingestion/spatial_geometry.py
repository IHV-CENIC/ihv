"""Derive capture-path and footprint geometry from parsed GPS evidence."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion.spatial_points import Coordinate, valid_tagged_lon_lat_points


def build_capture_geometry(
    sidecar_points: Sequence[Coordinate],
    embedded_points: Sequence[Coordinate],
) -> dict[str, Any] | None:
    """Build dataset-facing geometry from bounded sidecar and embedded GPS samples."""

    source_points = [("sidecar_gps", point) for point in sidecar_points] + [
        ("embedded_gps", point) for point in embedded_points
    ]
    valid = valid_tagged_lon_lat_points(source_points)
    if not valid:
        return None

    points = [point for _, point in valid]
    path_points = _dedupe_consecutive(points)
    bbox = _bbox(points)
    geometry: dict[str, Any] = {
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
    if bbox[0] != bbox[2] and bbox[1] != bbox[3]:
        geometry["footprint"] = _bbox_polygon(bbox)
    return geometry


def build_spatial_record_candidates(
    dataset_id: str,
    capture_geometry: Mapping[str, Any] | None,
    spatial_assignment: Mapping[str, Any] | None,
) -> list[dict[str, Any]]:
    """Build local spatial-record candidates for future PostGIS writes."""

    if capture_geometry is None:
        return []
    common = _assignment_fields(spatial_assignment)
    source = str(capture_geometry.get("geometry_source") or "gps_metadata")
    records: list[dict[str, Any]] = []
    if isinstance(capture_geometry.get("capture_path"), Mapping):
        records.append(
            {
                **common,
                "dataset_id": dataset_id,
                "geometry": capture_geometry["capture_path"],
                "geometry_source": source,
                "geometry_type": "line",
                "spatial_asset_id": f"{dataset_id}-capture-path",
            }
        )
    elif isinstance(capture_geometry.get("point"), Mapping):
        records.append(
            {
                **common,
                "dataset_id": dataset_id,
                "geometry": capture_geometry["point"],
                "geometry_source": source,
                "geometry_type": "point",
                "spatial_asset_id": f"{dataset_id}-gps-point",
            }
        )
    if isinstance(capture_geometry.get("footprint"), Mapping):
        records.append(
            {
                **common,
                "dataset_id": dataset_id,
                "geometry": capture_geometry["footprint"],
                "geometry_source": "derived_footprint",
                "geometry_type": "polygon",
                "spatial_asset_id": f"{dataset_id}-footprint",
            }
            )
    return records


def points_from_capture_geometry(value: Any) -> list[Coordinate]:
    """Extract assignment-ready GPS points from a capture geometry payload.

    Args:
        value: Capture geometry payload produced by ``build_capture_geometry``.

    Returns:
        Longitude/latitude points from the capture path or single point geometry,
        preserving coordinate order. Unsupported or missing geometry returns an
        empty list.
    """

    if not isinstance(value, Mapping):
        return []
    path = value.get("capture_path")
    if isinstance(path, Mapping):
        return _coordinates(path.get("coordinates"))
    point = value.get("point")
    if isinstance(point, Mapping):
        return _coordinates([point.get("coordinates")])
    return []


def _assignment_fields(spatial_assignment: Mapping[str, Any] | None) -> dict[str, Any]:
    if not spatial_assignment:
        return {}
    fields: dict[str, Any] = {}
    for key in (
        "assignment_confidence",
        "assignment_method",
        "block_id",
        "boundary_source",
        "nearest_block",
        "nearest_block_distance_m",
        "point_count",
        "route_id",
        "suggested_block_id",
    ):
        value = spatial_assignment.get(key)
        if value is not None:
            fields[key] = value
    return fields


def _bbox(points: Sequence[Coordinate]) -> tuple[float, float, float, float]:
    lons = [point[0] for point in points]
    lats = [point[1] for point in points]
    return min(lons), min(lats), max(lons), max(lats)


def _bbox_polygon(bbox: tuple[float, float, float, float]) -> dict[str, Any]:
    min_lon, min_lat, max_lon, max_lat = bbox
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [min_lon, min_lat],
                [max_lon, min_lat],
                [max_lon, max_lat],
                [min_lon, max_lat],
                [min_lon, min_lat],
            ]
        ],
    }


def _dedupe_consecutive(points: Sequence[Coordinate]) -> list[Coordinate]:
    deduped: list[Coordinate] = []
    for point in points:
        if not deduped or point != deduped[-1]:
            deduped.append(point)
    return deduped


def _coordinates(value: Any) -> list[Coordinate]:
    points: list[Coordinate] = []
    if not isinstance(value, Sequence) or isinstance(value, str):
        return points
    for item in value:
        if not isinstance(item, Sequence) or isinstance(item, str) or len(item) < 2:
            continue
        lon, lat = item[:2]
        points.append((float(lon), float(lat)))
    return points


def _geometry_source(sources: Sequence[str]) -> str:
    unique = sorted(set(sources))
    if len(unique) == 1:
        return unique[0]
    return "mixed_gps"


def _position(point: Coordinate) -> list[float]:
    return [point[0], point[1]]
