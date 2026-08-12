"""Project capture geometry into dataset-facing spatial-record candidates."""

from __future__ import annotations

from collections.abc import Mapping as _Mapping
from typing import Any as _Any

_SPATIAL_ASSET_ID_SUFFIXES = {
    "line": "capture-path",
    "point": "gps-point",
    "polygon": "footprint",
}


def build_spatial_record_candidates(
    dataset_id: str,
    capture_geometry: _Mapping[str, _Any] | None,
    spatial_assignment: _Mapping[str, _Any] | None,
) -> list[dict[str, _Any]]:
    """Build local spatial-record candidates for future PostGIS writes.

    Args:
        dataset_id: Dataset or set ID used as each stable spatial asset prefix.
        capture_geometry: Capture point/path and optional footprint payload.
        spatial_assignment: Optional block and route assignment evidence copied to each record.

    Returns:
        Point or path and optional footprint records ready for report or catalog persistence.
    """

    if capture_geometry is None:
        return []
    common = _assignment_fields(spatial_assignment)
    source = str(capture_geometry.get("geometry_source") or "gps_metadata")
    records: list[dict[str, _Any]] = []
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
    elif isinstance(capture_geometry.get("point"), _Mapping):
        records.append(
            _spatial_record_candidate(
                dataset_id,
                capture_geometry["point"],
                assignment_fields=common,
                geometry_source=source,
                geometry_type="point",
            )
        )
    if isinstance(capture_geometry.get("footprint"), _Mapping):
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


def capture_path_route_id(
    dataset_id: str,
    capture_geometry: _Mapping[str, _Any] | None,
) -> str | None:
    """Return the stable route ID for a capture-path geometry.

    Args:
        dataset_id: Dataset or set ID used as the stable route prefix.
        capture_geometry: Capture geometry payload that may include a ``capture_path``
            LineString.

    Returns:
        ``<dataset_id>-capture-path`` when a capture path is present, otherwise ``None``.
    """

    if capture_geometry is None or not isinstance(
        capture_geometry.get("capture_path"),
        _Mapping,
    ):
        return None
    return _spatial_asset_id(dataset_id, "line")


def _spatial_record_candidate(
    dataset_id: str,
    geometry: _Mapping[str, _Any],
    *,
    assignment_fields: _Mapping[str, _Any],
    geometry_source: str,
    geometry_type: str,
    spatial_asset_id_value: str | None = None,
) -> dict[str, _Any]:
    """Build one spatial-record payload from normalized fields."""

    asset_id = (
        spatial_asset_id_value
        if spatial_asset_id_value is not None
        else _spatial_asset_id(dataset_id, geometry_type)
    )
    return {
        **assignment_fields,
        "dataset_id": dataset_id,
        "geometry": geometry,
        "geometry_source": geometry_source,
        "geometry_type": geometry_type,
        "spatial_asset_id": asset_id,
    }


def _spatial_asset_id(dataset_id: str, geometry_type: str) -> str:
    """Return the stable spatial asset ID for a supported geometry type."""

    return f"{dataset_id}-{_SPATIAL_ASSET_ID_SUFFIXES[geometry_type]}"


def _assignment_fields(
    spatial_assignment: _Mapping[str, _Any] | None,
) -> dict[str, _Any]:
    """Copy the assignment fields persisted with every spatial record."""

    if not spatial_assignment:
        return {}
    fields: dict[str, _Any] = {}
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


__all__ = ["build_spatial_record_candidates", "capture_path_route_id"]
