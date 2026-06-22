"""Derive capture-path and footprint geometry from parsed GPS evidence."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion.spatial_points import Coordinate, valid_tagged_lon_lat_points

SPATIAL_ASSET_ID_SUFFIXES = {
    "line": "capture-path",
    "point": "gps-point",
    "polygon": "footprint",
}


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
    route_id = capture_path_route_id(dataset_id, capture_geometry)
    if route_id is not None:
        records.append(
            _spatial_record_candidate(
                dataset_id,
                capture_geometry["capture_path"],
                assignment_fields=common,
                geometry_source=source,
                geometry_type="line",
                spatial_asset_id_value=route_id,
            )
        )
    elif isinstance(capture_geometry.get("point"), Mapping):
        records.append(
            _spatial_record_candidate(
                dataset_id,
                capture_geometry["point"],
                assignment_fields=common,
                geometry_source=source,
                geometry_type="point",
            )
        )
    if isinstance(capture_geometry.get("footprint"), Mapping):
        records.append(
            _spatial_record_candidate(
                dataset_id,
                capture_geometry["footprint"],
                assignment_fields=common,
                geometry_source="derived_footprint",
                geometry_type="polygon",
            )
        )
    return records


def _spatial_record_candidate(
    dataset_id: str,
    geometry: Mapping[str, Any],
    *,
    assignment_fields: Mapping[str, Any],
    geometry_source: str,
    geometry_type: str,
    spatial_asset_id_value: str | None = None,
) -> dict[str, Any]:
    asset_id = (
        spatial_asset_id_value
        if spatial_asset_id_value is not None
        else spatial_asset_id(dataset_id, geometry_type)
    )
    return {
        **assignment_fields,
        "dataset_id": dataset_id,
        "geometry": geometry,
        "geometry_source": geometry_source,
        "geometry_type": geometry_type,
        "spatial_asset_id": asset_id,
    }


def spatial_asset_id(dataset_id: str, geometry_type: str) -> str:
    """Return the stable spatial asset ID for a dataset geometry type.

    Args:
        dataset_id: Dataset or set ID used as the stable asset prefix.
        geometry_type: Spatial-record geometry type such as ``line``, ``point``,
            or ``polygon``.

    Returns:
        Stable spatial asset ID in the form ``<dataset_id>-<suffix>``.

    Raises:
        KeyError: If ``geometry_type`` is not a supported spatial record type.
    """

    return f"{dataset_id}-{SPATIAL_ASSET_ID_SUFFIXES[geometry_type]}"


def capture_path_route_id(
    dataset_id: str,
    capture_geometry: Mapping[str, Any] | None,
) -> str | None:
    """Return the stable route ID for a capture-path geometry.

    Args:
        dataset_id: Dataset or set ID used as the stable route prefix.
        capture_geometry: Capture geometry payload that may include a
            ``capture_path`` LineString.

    Returns:
        ``<dataset_id>-capture-path`` when a capture path is present, otherwise
        ``None``.
    """

    if capture_geometry is None or not isinstance(
        capture_geometry.get("capture_path"),
        Mapping,
    ):
        return None
    return spatial_asset_id(dataset_id, "line")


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
        "ignored_block_counts",
        "ignored_block_outlier_threshold_ratio",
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
