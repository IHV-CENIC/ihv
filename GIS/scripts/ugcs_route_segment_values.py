"""Normalize one UgCS route segment for route-summary aggregation.

This owner decodes segment-local action, camera, altitude, waypoint, polygon, and pattern
values. Route-wide counting and ordered collection remain in
:mod:`GIS.scripts.ugcs_route_summary_segments`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from GIS.scripts.coordinate_parsing import format_decimal
from GIS.scripts.ugcs_route_points import COORDINATE_UNITS, coerce_route_point
from GIS.scripts.ugcs_route_summary_values import (
    clean_actions,
    clean_mapping,
    scalar_cell,
)
from scripts.text_values import stripped_text as _stripped_text


@dataclass(frozen=True)
class RouteSegmentValues:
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


def normalize_route_segment(
    segment: Mapping[str, Any],
    *,
    segment_index: int,
    coordinate_unit: str,
) -> RouteSegmentValues:
    """Normalize one UgCS segment without applying route-wide aggregation policy.

    Args:
        segment: UgCS route segment payload.
        segment_index: One-based source position retained in JSON-ready records.
        coordinate_unit: ``auto``, ``degrees``, or ``radians`` for waypoint coordinates.

    Returns:
        Typed segment-local values ready for route-wide aggregation.

    Raises:
        ValueError: If ``coordinate_unit`` is not a supported UgCS coordinate mode.
    """

    if coordinate_unit not in COORDINATE_UNITS:
        raise ValueError(f"Unsupported coordinate unit: {coordinate_unit}")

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

    return RouteSegmentValues(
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
    """Return one JSON-ready waypoint record when its coordinate is usable."""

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


__all__ = ["RouteSegmentValues", "normalize_route_segment"]
