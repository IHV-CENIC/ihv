"""Interpret UgCS route segments for route-summary row assembly.

The CSV row owner selects mission, route, and vehicle columns. This module owns the separate
single-pass traversal that normalizes waypoint, polygon, pattern, camera, altitude, and action
details without depending on CSV field names or source/output orchestration.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from GIS.scripts.ugcs_route_points import COORDINATE_UNITS, coerce_route_point
from GIS.scripts.ugcs_route_summary_values import (
    clean_actions,
    clean_mapping,
    decimal_text,
    scalar_cell,
    text_cell,
)


@dataclass(frozen=True)
class RouteSegmentSummary:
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


def summarize_route_segments(
    segments: Sequence[Mapping[str, Any]],
    *,
    coordinate_unit: str,
) -> RouteSegmentSummary:
    """Normalize the segment-owned values used by a route-summary row.

    The source list is traversed once so counts and JSON-ready records share identical segment
    positions and action filtering.

    Args:
        segments: Mapping-shaped UgCS route segments in source order.
        coordinate_unit: ``auto``, ``degrees``, or ``radians`` for waypoint coordinates.

    Returns:
        Typed counts and JSON-ready segment details without CSV rendering.

    Raises:
        ValueError: If ``coordinate_unit`` is not a supported UgCS coordinate mode.
    """

    if coordinate_unit not in COORDINATE_UNITS:
        raise ValueError(f"Unsupported coordinate unit: {coordinate_unit}")

    segment_type_counts: Counter[str] = Counter()
    action_type_counts: Counter[str] = Counter()
    polygon_count = 0
    cameras: list[str] = []
    altitude_types: list[str] = []
    pattern_parameters: list[dict[str, Any]] = []
    waypoints: list[dict[str, Any]] = []
    segment_actions: list[dict[str, Any]] = []

    for index, segment in enumerate(segments, start=1):
        segment_type = text_cell(segment.get("type")) or "Unknown"
        segment_type_counts[segment_type] += 1
        raw_actions = segment.get("actions")
        actions = (
            [action for action in raw_actions if isinstance(action, Mapping)]
            if isinstance(raw_actions, list)
            else []
        )
        action_type_counts.update(
            text_cell(action.get("type")) or "Unknown" for action in actions
        )
        if actions:
            segment_actions.append(
                {
                    "segment_index": index,
                    "type": segment_type,
                    "actions": clean_actions(actions),
                }
            )

        parameters = segment.get("parameters")
        if isinstance(parameters, Mapping):
            camera = scalar_cell(parameters.get("camera"))
            if camera:
                cameras.append(camera)

        point = segment.get("point")
        if isinstance(point, Mapping):
            altitude_types.append(text_cell(point.get("altitudeType")))
            route_point = coerce_route_point(point, coordinate_unit=coordinate_unit)
            if route_point is not None:
                longitude, latitude = route_point.lon_lat
                waypoints.append(
                    {
                        "segment_index": index,
                        "longitude": decimal_text(longitude),
                        "latitude": decimal_text(latitude),
                        "altitude": scalar_cell(point.get("altitude")),
                        "altitude_type": text_cell(point.get("altitudeType")),
                        "actions": clean_actions(actions),
                        "parameters": clean_mapping(parameters),
                    }
                )
        if isinstance(parameters, Mapping):
            altitude_types.append(text_cell(parameters.get("altitudeType")))

        polygon = segment.get("polygon")
        if isinstance(polygon, Mapping):
            polygon_count += 1
            altitude_types.extend(
                text_cell(payload.get("altitudeType"))
                for payload in polygon.get("points") or []
                if isinstance(payload, Mapping)
            )

        if segment_type != "Waypoint":
            pattern_parameters.append(
                {
                    "segment_index": index,
                    "type": segment_type,
                    "parameters": clean_mapping(parameters),
                }
            )

    return RouteSegmentSummary(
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


__all__ = ["RouteSegmentSummary", "summarize_route_segments"]
