"""Build independent route-footprint evidence for split candidates.

Ordered section labels alone cannot authorize a media split. This owner expands each section
to its adjacent evidence boundary, measures its target-block footprint independently, and
recognizes disconnected fully contained field blocks when ordered evidence is unavailable.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ingestion.spatial.footprints.boundary_fit import (
    build_boundary_fit_analysis,
    field_block_match_by_id,
)
from ingestion.spatial.spatial_kml import BlockPolygons, SpatialBoundaryPolygons
from ingestion.intake.split_candidates.evidence import GpsEvidence
from common.io.json_helpers import mapping_or_empty as _mapping


def attach_route_footprints(
    sections: Sequence[Mapping[str, Any]],
    evidence: Sequence[GpsEvidence],
    block_polygons: BlockPolygons,
) -> list[dict[str, Any]]:
    """Attach independent target-boundary footprint evidence to ordered sections.

    Args:
        sections: Contiguous block-labeled section payloads.
        evidence: Complete ordered GPS evidence used to construct the sections.
        block_polygons: Applicable physical field-block polygons.

    Returns:
        Detached section payloads with a ``route_footprint`` evidence object.
    """

    points_by_index = {index: item.point for index, item in enumerate(evidence)}
    enriched: list[dict[str, Any]] = []
    for section_index, raw_section in enumerate(sections):
        section = dict(raw_section)
        block_id = str(section.get("block_id") or "")
        anchor_start = int(section.get("start_index", 0))
        anchor_end = int(section.get("end_index", -1))
        if section_index == 0:
            start = 0
        else:
            previous_end = int(sections[section_index - 1].get("end_index", anchor_start))
            start = (previous_end + anchor_start) // 2 + 1
        if section_index == len(sections) - 1:
            end = len(evidence) - 1
        else:
            next_start = int(sections[section_index + 1].get("start_index", anchor_end))
            end = (anchor_end + next_start) // 2
        points = [
            points_by_index[index]
            for index in range(start, end + 1)
            if index in points_by_index
        ]
        polygons = block_polygons.get(block_id)
        fit = (
            build_boundary_fit_analysis(
                points,
                SpatialBoundaryPolygons.vineyard_only({block_id: polygons}),
            )
            if polygons
            else None
        )
        match = field_block_match_by_id(fit, block_id)
        section["route_footprint"] = {
            "block_id": block_id,
            "coverage_percent": (
                float(match.get("coverage_percent") or 0.0) if match else 0.0
            ),
            "footprint_point_count": int(_mapping(fit).get("footprint_point_count") or 0),
            "footprint_segment_count": int(_mapping(fit).get("footprint_segment_count") or 0),
            "method": "ordered_section_gps_footprint",
            "route_end_index": end,
            "route_start_index": start,
            "status": (
                "contained"
                if match and match.get("contained")
                else "partial"
                if match
                else "insufficient_footprint"
            ),
            "target_boundary_contained": bool(match and match.get("contained")),
        }
        enriched.append(section)
    return enriched


def nonadjacent_boundary_candidate(
    spatial_assignment: Mapping[str, Any] | None,
) -> dict[str, Any] | None:
    """Return a split marker for disconnected fully contained field blocks.

    Args:
        spatial_assignment: Serialized assignment and boundary-fit evidence.

    Returns:
        A boundary-only split candidate when multiple disconnected components are contained,
        otherwise ``None``.
    """

    if not isinstance(spatial_assignment, Mapping):
        return None
    fit = spatial_assignment.get("boundary_fit")
    if not isinstance(fit, Mapping):
        return None
    raw_components = fit.get("contained_field_block_components")
    if not isinstance(raw_components, Sequence) or isinstance(raw_components, str):
        return None
    components = [
        [str(block) for block in component if str(block).strip()]
        for component in raw_components
        if isinstance(component, Sequence) and not isinstance(component, str)
    ]
    components = [component for component in components if component]
    if len(components) <= 1:
        return None
    blocks = sorted({block for component in components for block in component})
    return {
        "action": "split_block",
        "candidate": True,
        "boundary_fit_only": True,
        "blocks": blocks,
        "block_components": components,
        "section_count": 0,
        "sections": [],
        "message": (
            "GPS footprint fully contains physically nonadjacent field blocks; "
            f"split review required: {', '.join(blocks)}"
        ),
    }


__all__ = ["attach_route_footprints", "nonadjacent_boundary_candidate"]
