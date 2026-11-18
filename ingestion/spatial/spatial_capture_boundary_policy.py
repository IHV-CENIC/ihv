"""Scope field and route boundaries to the current capture context.

Big-number UgCS route boundaries are useful evidence for M3M multispectral
flights, but they are not canonical field blocks and do not apply to every
capture source.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ingestion.media.altitude_samples import (
    ELLIPSOID_ALTITUDE_REFERENCE,
    RELATIVE_ALTITUDE_REFERENCE,
    coerce_altitude_m,
)
from ingestion.media.altitude_summaries import has_only_altitude_reference
from ingestion.spatial.spatial_boundary_labels import (
    is_big_route_boundary as _is_big_route_boundary,
)

BIG_ROUTE_BOUNDARY_MIN_AVERAGE_AGL_M = 50.0
SINGLE_BLOCK_SOURCE_TOKENS = frozenset({"a7cr", "glasses", "i360", "iphone", "phone"})
UAV_SOURCE_TOKENS = frozenset({"m3m", "mini"})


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

    Args:
        source: Normalized or raw capture-source name.
        asset_class: Classified asset class for the capture.
        modality: Classified capture modality.
        average_altitude_m: Set-level average altitude in meters.
        altitude_summary: Altitude-reference provenance for the set.

    Returns:
        Whether Big-number route polygons may participate in spatial matching.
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


def filter_route_boundaries_for_capture(
    route_boundary_polygons: Mapping[str, Sequence[Sequence[tuple[float, float]]]],
    *,
    source: str | None,
    asset_class: str | None,
    modality: str | None,
    average_altitude_m: Any = None,
    altitude_summary: Mapping[str, Any] | None = None,
) -> dict[str, list[list[tuple[float, float]]]]:
    """Return typed UgCS polygons after applying capture-specific scope rules.

    Args:
        route_boundary_polygons: UgCS route polygons keyed by route ID.
        source: Normalized or raw capture-source name.
        asset_class: Classified asset class for the capture.
        modality: Classified capture modality.
        average_altitude_m: Set-level average altitude in meters.
        altitude_summary: Altitude-reference provenance for the set.

    Returns:
        Route polygon copies limited to envelopes applicable to the capture.
    """

    if field_blocks_only_for_capture(source=source):
        return {}

    if big_route_boundaries_apply_to(
        source=source,
        asset_class=asset_class,
        modality=modality,
        average_altitude_m=average_altitude_m,
        altitude_summary=altitude_summary,
    ):
        return {
            str(block_id): [list(polygon) for polygon in polygons]
            for block_id, polygons in route_boundary_polygons.items()
        }
    return {
        str(block_id): [list(polygon) for polygon in polygons]
        for block_id, polygons in route_boundary_polygons.items()
        if not _is_big_route_boundary(str(block_id))
    }


__all__ = [
    "BIG_ROUTE_BOUNDARY_MIN_AVERAGE_AGL_M",
    "SINGLE_BLOCK_SOURCE_TOKENS",
    "UAV_SOURCE_TOKENS",
    "big_route_boundaries_apply_to",
    "field_blocks_only_for_capture",
    "filter_route_boundaries_for_capture",
]
