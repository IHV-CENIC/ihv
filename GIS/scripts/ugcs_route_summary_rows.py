"""Build CSV-ready UgCS route summary rows from mission exports.

The route-summary CLI owns source loading, CSV writing, and manifest output. This module owns
the in-memory transformation from one UgCS mission payload to stable CSV cell values, including
route KML links and optional vineyard block attribution.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from GIS.scripts.ugcs_route_geometry import (
    COORDINATE_UNITS,
    coerce_route_point,
    extract_route_boundaries,
    route_blocks_covered,
    route_points_from_segments,
)
from GIS.scripts.ugcs_route_sources import SourcePayload, safe_path_component
from GIS.scripts.ugcs_route_summary_values import (
    clean_actions,
    clean_mapping,
    decimal_text,
    joined_counts,
    joined_unique,
    json_cell,
    scalar_cell,
    selected_mapping,
    text_cell,
    timestamp_cell,
)
from map.ingestion.spatial_kml import BlockPolygons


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
    output_dir: Path,
    block_polygons: BlockPolygons | None = None,
    coordinate_unit: str = "auto",
) -> list[dict[str, str]]:
    """Return CSV-ready route summary rows for one UgCS source payload.

    Args:
        source: UgCS mission source payload and source metadata.
        output_dir: Route-boundary output directory used to render relative KML links.
        block_polygons: Optional block polygons used to infer covered vineyard blocks.
        coordinate_unit: Input coordinate unit, matching the boundary extractor choices.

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

    mission_name = text_cell(mission.get("name")) or Path(source.name).stem
    route_kml_files = _route_kml_files(source, output_dir, coordinate_unit=coordinate_unit)
    vehicle_profiles = _vehicle_profiles(source.payload.get("vehicleProfiles"))
    rows: list[dict[str, str]] = []
    for route_index, route in enumerate(routes, start=1):
        if not isinstance(route, Mapping):
            continue
        route_name = text_cell(route.get("name")) or f"Route {route_index}"
        segments = route.get("segments")
        segment_list = (
            [item for item in segments if isinstance(item, Mapping)]
            if isinstance(segments, list)
            else []
        )
        vehicle_profile_name = text_cell(route.get("vehicleProfile"))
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
                "vehicle_type": text_cell(vehicle_profile.get("vehicleType")),
                "vehicle_platform_code": text_cell(vehicle_profile.get("platformCode")),
                "safe_altitude_m": scalar_cell(route.get("safeAltitude")),
                "max_altitude_m": scalar_cell(route.get("maxAltitude")),
                "initial_speed_mps": scalar_cell(route.get("initialSpeed")),
                "max_speed_mps": scalar_cell(route.get("maxSpeed")),
                "takeoff_height_m": scalar_cell(route.get("takeoffHeight")),
                "corner_radius_m": scalar_cell(route.get("cornerRadius")),
                "trajectory_type": text_cell(route.get("trajectoryType")),
                "segment_count": str(len(segment_list)),
                "waypoint_count": str(_segment_type_counts(segment_list).get("Waypoint", 0)),
                "polygon_count": str(
                    sum(1 for item in segment_list if isinstance(item.get("polygon"), Mapping))
                ),
                "pattern_types": joined_counts(_pattern_type_counts(segment_list)),
                "action_types": joined_counts(_action_type_counts(segment_list)),
                "cameras": joined_unique(_segment_parameter_values(segment_list, "camera")),
                "altitude_types": joined_unique(_altitude_types(segment_list)),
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
                "pattern_parameters_json": json_cell(_pattern_parameters(segment_list)),
                "waypoints_json": json_cell(
                    _waypoints(segment_list, coordinate_unit=coordinate_unit)
                ),
                "segment_actions_json": json_cell(_segment_actions(segment_list)),
            }
        )
    return rows


def _route_kml_files(
    source: SourcePayload,
    output_dir: Path,
    *,
    coordinate_unit: str,
) -> dict[int, str]:
    """Return route-index to generated boundary-KML path for polygon-bearing routes."""

    source_dir_name = safe_path_component(Path(source.name).stem, fallback="source")
    routes, _ = extract_route_boundaries(source, coordinate_unit=coordinate_unit)
    used_names: Counter[str] = Counter()
    files: dict[int, str] = {}
    for route in routes:
        base_name = safe_path_component(
            route.route_name,
            fallback=f"route-{route.route_index}",
        )
        used_names[base_name] += 1
        suffix = "" if used_names[base_name] == 1 else f"-{used_names[base_name]}"
        path = output_dir / source_dir_name / f"{base_name}{suffix}.kml"
        files[route.route_index] = path.relative_to(output_dir).as_posix()
    return files


def _vehicle_profiles(value: Any) -> dict[str, Mapping[str, Any]]:
    """Index UgCS vehicle profile payloads by name."""

    if not isinstance(value, list):
        return {}
    return {
        text_cell(item.get("name")): item
        for item in value
        if isinstance(item, Mapping) and text_cell(item.get("name"))
    }


def _segment_type_counts(segments: Sequence[Mapping[str, Any]]) -> Counter[str]:
    """Count segment types."""

    return Counter(text_cell(item.get("type")) or "Unknown" for item in segments)


def _pattern_type_counts(segments: Sequence[Mapping[str, Any]]) -> Counter[str]:
    """Count non-waypoint route pattern segment types."""

    return Counter(
        segment_type
        for segment_type, count in _segment_type_counts(segments).items()
        if segment_type != "Waypoint"
        for _ in range(count)
    )


def _action_type_counts(segments: Sequence[Mapping[str, Any]]) -> Counter[str]:
    """Count route action types across all segments."""

    return Counter(
        text_cell(action.get("type")) or "Unknown"
        for segment in segments
        for action in _actions(segment)
    )


def _segment_parameter_values(
    segments: Sequence[Mapping[str, Any]],
    key: str,
) -> list[str]:
    """Return unique non-empty segment parameter values for one key."""

    values: list[str] = []
    for segment in segments:
        parameters = segment.get("parameters")
        if not isinstance(parameters, Mapping):
            continue
        value = scalar_cell(parameters.get(key))
        if value:
            values.append(value)
    return values


def _altitude_types(segments: Sequence[Mapping[str, Any]]) -> list[str]:
    """Collect route altitude type values from points and segment parameters."""

    values: list[str] = []
    for segment in segments:
        point = segment.get("point")
        if isinstance(point, Mapping):
            values.append(text_cell(point.get("altitudeType")))
        parameters = segment.get("parameters")
        if isinstance(parameters, Mapping):
            values.append(text_cell(parameters.get("altitudeType")))
        polygon = segment.get("polygon")
        if isinstance(polygon, Mapping):
            for payload in polygon.get("points") or []:
                if isinstance(payload, Mapping):
                    values.append(text_cell(payload.get("altitudeType")))
    return values


def _pattern_parameters(segments: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Return parameter payloads for non-waypoint route patterns."""

    payloads: list[dict[str, Any]] = []
    for index, segment in enumerate(segments, start=1):
        segment_type = text_cell(segment.get("type")) or "Unknown"
        if segment_type == "Waypoint":
            continue
        payloads.append(
            {
                "segment_index": index,
                "type": segment_type,
                "parameters": clean_mapping(segment.get("parameters")),
            }
        )
    return payloads


def _waypoints(
    segments: Sequence[Mapping[str, Any]],
    *,
    coordinate_unit: str,
) -> list[dict[str, Any]]:
    """Return waypoint point/action payloads for route replication."""

    waypoints: list[dict[str, Any]] = []
    for index, segment in enumerate(segments, start=1):
        point = segment.get("point")
        if not isinstance(point, Mapping):
            continue
        route_point = coerce_route_point(point, coordinate_unit=coordinate_unit)
        if route_point is None:
            continue
        lon_lat = route_point.lon_lat
        waypoints.append(
            {
                "segment_index": index,
                "longitude": decimal_text(lon_lat[0]),
                "latitude": decimal_text(lon_lat[1]),
                "altitude": scalar_cell(point.get("altitude")),
                "altitude_type": text_cell(point.get("altitudeType")),
                "actions": clean_actions(_actions(segment)),
                "parameters": clean_mapping(segment.get("parameters")),
            }
        )
    return waypoints


def _segment_actions(segments: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Return action payloads by segment."""

    return [
        {
            "segment_index": index,
            "type": text_cell(segment.get("type")) or "Unknown",
            "actions": clean_actions(_actions(segment)),
        }
        for index, segment in enumerate(segments, start=1)
        if _actions(segment)
    ]


def _actions(segment: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Return action mappings for one segment."""

    actions = segment.get("actions")
    if not isinstance(actions, list):
        return []
    return [action for action in actions if isinstance(action, Mapping)]
