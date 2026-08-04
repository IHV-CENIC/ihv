"""Route-boundary predicates and capture-type filters for spatial matching.

UgCS route boundaries are useful report evidence for M3M multispectral flights,
but they are not canonical field blocks. This module owns the label predicates
and Big-number filtering rules shared by spatial assignment, split-candidate
detection, and best-fit scoring.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import re
from typing import Any

from map.ingestion.altitude_samples import (
    ELLIPSOID_ALTITUDE_REFERENCE,
    RELATIVE_ALTITUDE_REFERENCE,
    coerce_altitude_m,
)
from map.ingestion.altitude_summaries import (
    has_only_altitude_reference,
)

FIELD_BLOCK_KIND = "field_block"
ROUTE_BOUNDARY_KIND = "route_boundary"
BIG_ROUTE_BOUNDARY_RE = re.compile(r"^big\s*\d+\b")
BIG_ROUTE_BOUNDARY_MIN_AVERAGE_AGL_M = 50.0
SINGLE_BLOCK_SOURCE_TOKENS = frozenset({"glasses", "i360", "iphone", "phone"})


def boundary_kind(block_id: str) -> str:
    """Return the coarse boundary kind for a field or UgCS route label."""

    normalized = block_id.strip().lower()
    if normalized.endswith(" boundary"):
        return ROUTE_BOUNDARY_KIND
    return FIELD_BLOCK_KIND


def is_route_boundary(block_id: str) -> bool:
    """Return whether a boundary label represents a UgCS route-style boundary."""

    return boundary_kind(block_id) == ROUTE_BOUNDARY_KIND


def is_big_route_boundary(block_id: str) -> bool:
    """Return whether a boundary label is one of the Big-number flight boundaries."""

    return is_route_boundary(block_id) and bool(
        BIG_ROUTE_BOUNDARY_RE.match(block_id.strip().lower())
    )


def big_route_boundaries_apply_to(
    *,
    source: str | None,
    asset_class: str | None,
    modality: str | None,
    average_altitude_m: Any = None,
    altitude_summary: Mapping[str, Any] | None = None,
) -> bool:
    """Return whether Big-number route boundaries apply to this capture type.

    Big-number route boundaries are only flown for M3M multispectral captures
    with above-50 m height evidence. Relative altitude is preferred when DJI
    sidecars expose it; current M3M MRK route captures often expose only Ellh,
    so all-ellipsoid summaries are also allowed as an M3M-specific fallback.
    Mini, non-M3M, and M3M captures whose altitude is GPS/MSL/absolute/generic
    height should not be matched against Big-number route boundaries.
    """

    if str(source or "").strip().lower() != "m3m":
        return False
    is_multispectral = (
        str(asset_class or "").strip().lower() == "drone_multispectral"
        or str(modality or "").strip().lower() == "multispectral"
    )
    if not is_multispectral:
        return False
    average_altitude = coerce_altitude_m(average_altitude_m)
    return (
        average_altitude is not None
        and average_altitude > BIG_ROUTE_BOUNDARY_MIN_AVERAGE_AGL_M
        and _has_supported_big_route_altitude_reference(altitude_summary)
    )


def _has_supported_big_route_altitude_reference(
    altitude_summary: Mapping[str, Any] | None,
) -> bool:
    """Return whether altitude provenance can gate Big-number M3M routes."""

    return has_only_altitude_reference(
        altitude_summary,
        RELATIVE_ALTITUDE_REFERENCE,
    ) or has_only_altitude_reference(
        altitude_summary,
        ELLIPSOID_ALTITUDE_REFERENCE,
    )


def field_blocks_only_for_capture(*, source: str | None) -> bool:
    """Return whether this capture source should ignore all route boundaries."""

    return str(source or "").strip().lower() in SINGLE_BLOCK_SOURCE_TOKENS


def filter_big_route_boundaries_for_capture(
    block_polygons: Mapping[str, Sequence[Sequence[tuple[float, float]]]],
    *,
    source: str | None,
    asset_class: str | None,
    modality: str | None,
    average_altitude_m: Any = None,
    altitude_summary: Mapping[str, Any] | None = None,
) -> dict[str, list[list[tuple[float, float]]]]:
    """Return polygons after applying source-specific route-boundary scope rules."""

    if field_blocks_only_for_capture(source=source):
        return {
            str(block_id): [list(polygon) for polygon in polygons]
            for block_id, polygons in block_polygons.items()
            if not is_route_boundary(str(block_id))
        }

    if big_route_boundaries_apply_to(
        source=source,
        asset_class=asset_class,
        modality=modality,
        average_altitude_m=average_altitude_m,
        altitude_summary=altitude_summary,
    ):
        return {
            str(block_id): [list(polygon) for polygon in polygons]
            for block_id, polygons in block_polygons.items()
        }
    return {
        str(block_id): [list(polygon) for polygon in polygons]
        for block_id, polygons in block_polygons.items()
        if not is_big_route_boundary(str(block_id))
    }


def route_boundary_assignment_block(
    spatial_assignment: Mapping[str, object] | None,
) -> str | None:
    """Return the assigned route-boundary block from a spatial assignment.

    Args:
        spatial_assignment: Serialized spatial assignment payload from the
            assignment helper.

    Returns:
        The route-boundary block ID when assignment evidence selected one, or
        ``None`` when the assignment is absent or points to a field block.
    """

    if not isinstance(spatial_assignment, Mapping):
        return None
    block_id = str(spatial_assignment.get("block_id") or "").strip()
    if block_id and is_route_boundary(block_id):
        return block_id
    return None


def route_boundary_review_reason(block_id: str) -> str:
    """Return the sorting-review reason for a route-boundary assignment."""

    return f"route boundary {block_id} requires field-block review"


__all__ = [
    "BIG_ROUTE_BOUNDARY_MIN_AVERAGE_AGL_M",
    "FIELD_BLOCK_KIND",
    "ROUTE_BOUNDARY_KIND",
    "SINGLE_BLOCK_SOURCE_TOKENS",
    "big_route_boundaries_apply_to",
    "boundary_kind",
    "field_blocks_only_for_capture",
    "filter_big_route_boundaries_for_capture",
    "is_big_route_boundary",
    "is_route_boundary",
    "route_boundary_assignment_block",
    "route_boundary_review_reason",
]
