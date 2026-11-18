"""Build complete CSV-ready UgCS route summary rows from mission exports.

Own segment decoding, route aggregation, and row projection together. Source loading,
coordinate parsing, shared cell rendering, and output planning retain their owners."""

from __future__ import annotations
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any
from GIS.scripts.ugcs_route_coverage import route_blocks_covered
from GIS.scripts.ugcs_route_points import (
    COORDINATE_UNITS,
    route_points_from_segments,
    coerce_route_point,
)
from GIS.scripts.ugcs_route_outputs import (
    SourceRouteBoundaryOutputs,
    plan_route_boundary_outputs,
)
from GIS.scripts.ugcs_route_sources import SourcePayload
from GIS.scripts.ugcs_route_summary_values import (
    joined_counts,
    joined_unique,
    json_cell,
    scalar_cell,
    selected_mapping,
    timestamp_cell,
    clean_actions,
    clean_mapping,
)
from ingestion.spatial.spatial_kml import BlockPolygons
from common.values.text_values import stripped_text as _stripped_text
from collections import Counter
from dataclasses import dataclass
from GIS.scripts.coordinate_parsing import format_decimal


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


@dataclass(frozen=True)
class _RouteSegmentSummary:
    """Hold normalized segment details needed by one route-summary row.

    Attributes:
        segment_count: Number of mapping-shaped source segments.
        waypoint_count: Number of segments whose declared type is ``Waypoint``.
        polygon_count: Number of segments containing a mapping-shaped polygon.
        pattern_type_counts: Non-waypoint segment counts keyed by declared type.
        action_type_counts: Action counts across all segments keyed by declared type.
        cameras: Non-empty camera parameter values in source order.
        altitude_types: Point, parameter, and polygon altitude types in source order.
        pattern_parameters: Normalized non-waypoint parameter payloads.
        waypoints: Normalized waypoint coordinates, actions, and parameters.
        segment_actions: Normalized action payloads grouped by segment.
    """

    segment_count: int
    waypoint_count: int
    polygon_count: int
    pattern_type_counts: dict[str, int]
    action_type_counts: dict[str, int]
    cameras: tuple[str, ...]
    altitude_types: tuple[str, ...]
    pattern_parameters: tuple[dict[str, Any], ...]
    waypoints: tuple[dict[str, Any], ...]
    segment_actions: tuple[dict[str, Any], ...]


def _summarize_route_segments(
    segments: Sequence[Mapping[str, Any]],
    *,
    coordinate_unit: str,
) -> _RouteSegmentSummary:
    """Normalize the segment-owned values used by a route-summary row.

    The source list is traversed once so counts and JSON-ready records share identical segment
    positions and action filtering.

    Args:
        segments: Mapping-shaped UgCS route segments in source order.
        coordinate_unit: ``auto``, ``degrees``, or ``radians`` for waypoint coordinates.

    Returns:
        Typed counts and JSON-ready segment details without CSV rendering.

    """

    segment_type_counts: Counter[str] = Counter()
    action_type_counts: Counter[str] = Counter()
    polygon_count = 0
    cameras: list[str] = []
    altitude_types: list[str] = []
    pattern_parameters: list[dict[str, Any]] = []
    waypoints: list[dict[str, Any]] = []
    segment_actions: list[dict[str, Any]] = []

    for index, segment in enumerate(segments, start=1):
        values = _normalize_route_segment(
            segment,
            segment_index=index,
            coordinate_unit=coordinate_unit,
        )
        segment_type_counts[values.segment_type] += 1
        action_type_counts.update(values.action_types)
        polygon_count += int(values.has_polygon)
        altitude_types.extend(values.altitude_types)
        if values.camera:
            cameras.append(values.camera)
        if values.pattern_parameters is not None:
            pattern_parameters.append(values.pattern_parameters)
        if values.waypoint is not None:
            waypoints.append(values.waypoint)
        if values.segment_actions is not None:
            segment_actions.append(values.segment_actions)

    return _RouteSegmentSummary(
        segment_count=len(segments),
        waypoint_count=segment_type_counts.get("Waypoint", 0),
        polygon_count=polygon_count,
        pattern_type_counts={
            segment_type: count
            for segment_type, count in segment_type_counts.items()
            if segment_type != "Waypoint"
        },
        action_type_counts=dict(action_type_counts),
        cameras=tuple(cameras),
        altitude_types=tuple(altitude_types),
        pattern_parameters=tuple(pattern_parameters),
        waypoints=tuple(waypoints),
        segment_actions=tuple(segment_actions),
    )


@dataclass(frozen=True)
class _RouteSegmentValues:
    """Hold normalized values contributed by one route segment.

    Attributes:
        segment_type: Declared segment type or ``Unknown``.
        action_types: Declared action types in source order.
        camera: Non-empty camera parameter value, when present.
        altitude_types: Point, parameter, and polygon altitude types in source order.
        has_polygon: Whether the segment contains a mapping-shaped polygon.
        pattern_parameters: Non-waypoint pattern record, or ``None`` for a waypoint.
        waypoint: Normalized waypoint record when the point is usable.
        segment_actions: Normalized segment action record when actions are present.
    """

    segment_type: str
    action_types: tuple[str, ...]
    camera: str
    altitude_types: tuple[str, ...]
    has_polygon: bool
    pattern_parameters: dict[str, Any] | None
    waypoint: dict[str, Any] | None
    segment_actions: dict[str, Any] | None


def _normalize_route_segment(
    segment: Mapping[str, Any],
    *,
    segment_index: int,
    coordinate_unit: str,
) -> _RouteSegmentValues:
    """Normalize one UgCS segment without applying route-wide aggregation policy.

    Args:
        segment: UgCS route segment payload.
        segment_index: One-based source position retained in JSON-ready records.
        coordinate_unit: ``auto``, ``degrees``, or ``radians`` for waypoint coordinates.

    Returns:
        Typed segment-local values ready for route-wide aggregation.

    """

    segment_type = _stripped_text(segment.get("type")) or "Unknown"
    actions = _mapping_actions(segment.get("actions"))
    cleaned_actions = clean_actions(actions)
    parameters = segment.get("parameters")
    parameter_mapping = parameters if isinstance(parameters, Mapping) else None
    polygon_altitudes, has_polygon = _polygon_altitude_types(segment.get("polygon"))

    altitude_types: list[str] = []
    point = segment.get("point")
    if isinstance(point, Mapping):
        altitude_types.append(_stripped_text(point.get("altitudeType")))
    if parameter_mapping is not None:
        altitude_types.append(_stripped_text(parameter_mapping.get("altitudeType")))
    altitude_types.extend(polygon_altitudes)

    return _RouteSegmentValues(
        segment_type=segment_type,
        action_types=tuple(
            _stripped_text(action.get("type")) or "Unknown" for action in actions
        ),
        camera=(
            scalar_cell(parameter_mapping.get("camera"))
            if parameter_mapping is not None
            else ""
        ),
        altitude_types=tuple(altitude_types),
        has_polygon=has_polygon,
        pattern_parameters=(
            None
            if segment_type == "Waypoint"
            else {
                "segment_index": segment_index,
                "type": segment_type,
                "parameters": clean_mapping(parameters),
            }
        ),
        waypoint=_waypoint_record(
            point,
            segment_index=segment_index,
            coordinate_unit=coordinate_unit,
            actions=cleaned_actions,
            parameters=parameters,
        ),
        segment_actions=(
            {
                "segment_index": segment_index,
                "type": segment_type,
                "actions": cleaned_actions,
            }
            if actions
            else None
        ),
    )


def _mapping_actions(value: Any) -> list[Mapping[str, Any]]:
    """Return mapping-shaped actions from one segment payload."""

    if not isinstance(value, list):
        return []
    return [action for action in value if isinstance(action, Mapping)]


def _waypoint_record(
    point: Any,
    *,
    segment_index: int,
    coordinate_unit: str,
    actions: list[dict[str, Any]],
    parameters: Any,
) -> dict[str, Any] | None:
    """Return one JSON-ready waypoint record when its coordinate is usable.

    Args:
        point: Segment point payload, which can be absent or malformed.
        segment_index: One-based segment position retained in the output.
        coordinate_unit: Validated coordinate mode used to decode the point.
        actions: Filtered action records attached to this waypoint.
        parameters: Raw segment parameters passed through mapping cleanup.

    Returns:
        The waypoint record, or None when the point is absent or unusable.
    """

    if not isinstance(point, Mapping):
        return None
    route_point = coerce_route_point(point, coordinate_unit=coordinate_unit)
    if route_point is None:
        return None
    longitude, latitude = route_point.lon_lat
    return {
        "segment_index": segment_index,
        "longitude": format_decimal(longitude),
        "latitude": format_decimal(latitude),
        "altitude": scalar_cell(point.get("altitude")),
        "altitude_type": _stripped_text(point.get("altitudeType")),
        "actions": actions,
        "parameters": clean_mapping(parameters),
    }


def _polygon_altitude_types(value: Any) -> tuple[tuple[str, ...], bool]:
    """Return polygon point altitude types and polygon presence."""

    if not isinstance(value, Mapping):
        return (), False
    altitude_types = tuple(
        _stripped_text(point.get("altitudeType"))
        for point in value.get("points") or []
        if isinstance(point, Mapping)
    )
    return altitude_types, True


__all__ = ["route_summary_rows"]
