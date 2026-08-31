"""Build CSV-ready UgCS route summary rows from mission exports.

The route-summary CLI owns source loading, CSV writing, and manifest output. This module owns
the in-memory transformation from one UgCS mission payload to stable CSV cell values, including
route KML links and optional vineyard block attribution.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from GIS.scripts.ugcs_route_coverage import route_blocks_covered
from GIS.scripts.ugcs_route_points import (
    COORDINATE_UNITS,
    route_points_from_segments,
)
from GIS.scripts.ugcs_route_outputs import (
    SourceRouteBoundaryOutputs,
    plan_route_boundary_outputs,
)
from GIS.scripts.ugcs_route_sources import SourcePayload
from GIS.scripts.ugcs_route_summary_segments import (
    summarize_route_segments as _summarize_route_segments,
)
from GIS.scripts.ugcs_route_summary_values import (
    joined_counts,
    joined_unique,
    json_cell,
    scalar_cell,
    selected_mapping,
    timestamp_cell,
)
from map.ingestion.spatial_kml import BlockPolygons
from scripts.text_values import stripped_text as _stripped_text


ROUTE_PARAMETER_FIELDS = (
    "safeAltitude",
    "maxAltitude",
    "initialSpeed",
    "maxSpeed",
    "takeoffHeight",
    "cornerRadius",
    "trajectoryType",
    "startDelay",
    "scheduledTime",
    "checkAerodromeNfz",
    "checkCustomNfz",
)
VEHICLE_PARAMETER_FIELDS = (
    "height",
    "width",
    "length",
    "maxHorizontalSpeed",
    "maxAltitude",
    "maxAltitudeAgl",
    "maxFlightTime",
    "maxWaypoints",
    "defaultHorizontalSpeed",
    "cornerRadius",
)


def route_summary_rows(
    source: SourcePayload,
    *,
    block_polygons: BlockPolygons | None = None,
    coordinate_unit: str = "auto",
    boundary_outputs: SourceRouteBoundaryOutputs | None = None,
) -> list[dict[str, str]]:
    """Return CSV-ready route summary rows for one UgCS source payload.

    Args:
        source: UgCS mission source payload and source metadata.
        block_polygons: Optional block polygons used to infer covered vineyard blocks.
        coordinate_unit: Input coordinate unit, matching the boundary extractor choices.
        boundary_outputs: Optional precomputed boundary-output plan for this source. When
            omitted, the shared planner derives the same KML links used by the exporter.

    Returns:
        CSV rows in source route order. Invalid non-route payloads produce an empty list.

    Raises:
        ValueError: If ``coordinate_unit`` is not one of the supported UgCS coordinate modes.
    """

    if coordinate_unit not in COORDINATE_UNITS:
        raise ValueError(f"Unsupported coordinate unit: {coordinate_unit}")
    mission = source.payload.get("mission")
    if not isinstance(mission, Mapping):
        return []
    routes = mission.get("routes")
    if not isinstance(routes, list):
        return []

    mission_name = _stripped_text(mission.get("name")) or Path(source.name).stem
    planned_outputs = boundary_outputs or plan_route_boundary_outputs(
        source,
        coordinate_unit=coordinate_unit,
    )
    route_kml_files = planned_outputs.kml_paths_by_route_index()
    vehicle_profiles = _vehicle_profiles(source.payload.get("vehicleProfiles"))
    rows: list[dict[str, str]] = []
    for route_index, route in enumerate(routes, start=1):
        if not isinstance(route, Mapping):
            continue
        route_name = _stripped_text(route.get("name")) or f"Route {route_index}"
        segments = route.get("segments")
        segment_list = (
            [item for item in segments if isinstance(item, Mapping)]
            if isinstance(segments, list)
            else []
        )
        segment_summary = _summarize_route_segments(
            segment_list,
            coordinate_unit=coordinate_unit,
        )
        vehicle_profile_name = _stripped_text(route.get("vehicleProfile"))
        vehicle_profile = vehicle_profiles.get(vehicle_profile_name, {})
        route_points = route_points_from_segments(
            segment_list, coordinate_unit=coordinate_unit
        )
        rows.append(
            {
                "source_file": source.name,
                "source_uri": source.uri,
                "mission_name": mission_name,
                "mission_created_at": timestamp_cell(mission.get("creationTime")),
                "route_index": str(route_index),
                "route_name": route_name,
                "route_kml": route_kml_files.get(route_index, ""),
                "blocks_covered": route_blocks_covered(route_points, block_polygons),
                "vehicle_profile": vehicle_profile_name,
                "vehicle_type": _stripped_text(vehicle_profile.get("vehicleType")),
                "vehicle_platform_code": _stripped_text(vehicle_profile.get("platformCode")),
                "safe_altitude_m": scalar_cell(route.get("safeAltitude")),
                "max_altitude_m": scalar_cell(route.get("maxAltitude")),
                "initial_speed_mps": scalar_cell(route.get("initialSpeed")),
                "max_speed_mps": scalar_cell(route.get("maxSpeed")),
                "takeoff_height_m": scalar_cell(route.get("takeoffHeight")),
                "corner_radius_m": scalar_cell(route.get("cornerRadius")),
                "trajectory_type": _stripped_text(route.get("trajectoryType")),
                "segment_count": str(segment_summary.segment_count),
                "waypoint_count": str(segment_summary.waypoint_count),
                "polygon_count": str(segment_summary.polygon_count),
                "pattern_types": joined_counts(segment_summary.pattern_type_counts),
                "action_types": joined_counts(segment_summary.action_type_counts),
                "cameras": joined_unique(segment_summary.cameras),
                "altitude_types": joined_unique(segment_summary.altitude_types),
                "route_parameters_json": json_cell(
                    selected_mapping(route, ROUTE_PARAMETER_FIELDS)
                ),
                "vehicle_parameters_json": json_cell(
                    selected_mapping(
                        vehicle_profile.get("parameters"),
                        VEHICLE_PARAMETER_FIELDS,
                    )
                ),
                "failsafes_json": json_cell(route.get("failsafes")),
                "pattern_parameters_json": json_cell(list(segment_summary.pattern_parameters)),
                "waypoints_json": json_cell(list(segment_summary.waypoints)),
                "segment_actions_json": json_cell(list(segment_summary.segment_actions)),
            }
        )
    return rows


def _vehicle_profiles(value: Any) -> dict[str, Mapping[str, Any]]:
    """Index UgCS vehicle profile payloads by normalized name.

    Args:
        value: Raw mission-level vehicle-profile collection.

    Returns:
        Mapping-shaped profiles keyed by non-empty normalized name.
    """

    if not isinstance(value, list):
        return {}
    return {
        _stripped_text(item.get("name")): item
        for item in value
        if isinstance(item, Mapping) and _stripped_text(item.get("name"))
    }


__all__ = ["route_summary_rows"]
