"""Sorted-destination planning for unsorted intake set records.

Unsorted set assembly gathers file metadata, GPS evidence, and spatial
assignment. This module owns the next step: turning that evidence into the
stable ``sorting_candidate`` payload with destination paths, ready/review
status, and human-facing review reasons.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ingestion.intake.unsorted_intake_paths import sorting_destination_prefix
from ingestion.spatial.spatial_boundary_labels import canonical_block_id, block_alias
from storage.s3.s3_uri import s3_uri as _s3_uri


def _route_boundary_assignment_id(
    spatial_assignment: Mapping[str, Any] | None,
) -> str | None:
    """Return explicit route-boundary evidence from a spatial assignment."""

    if not isinstance(spatial_assignment, Mapping):
        return None
    route_boundary_id = str(spatial_assignment.get("route_boundary_id") or "").strip()
    return route_boundary_id or None


def _route_boundary_review_reason(block_id: str) -> str:
    """Return the sorting-review reason for a route-boundary assignment."""

    return f"route boundary {block_id} requires field-block review"


def build_sorting_candidate(
    bucket: str,
    sorted_prefix: str,
    *,
    block_id: str | None,
    capture_date: str | None,
    source: str,
    set_name: str,
    classification: Mapping[str, Any],
    spatial_assignment: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the proposed sorted destination and review reasons for a set.

    Args:
        bucket: S3 bucket that owns the sorted destination prefix.
        sorted_prefix: Root prefix for canonical sorted block paths.
        block_id: Canonical field block selected for automated sorting, or
            ``None`` when review is required.
        capture_date: Capture date used in sorted destination paths.
        source: Source platform segment such as ``m3m``, ``mini``, or ``i360``.
        set_name: Human-readable set name used as the destination leaf.
        classification: Classification payload with confidence and reasons.
        spatial_assignment: Optional spatial assignment payload used to carry
            block review reasons forward.

    Returns:
        Serialized ``sorting_candidate`` payload used by review, copy/tagging,
        and downstream catalog stages.
    """

    if block_id is not None:
        block_id = canonical_block_id(block_id)
    reasons = list(classification.get("reasons") or [])
    if block_id is None:
        route_boundary_match = _route_boundary_assignment_id(spatial_assignment)
        if spatial_assignment:
            reasons.extend(str(reason) for reason in spatial_assignment.get("reasons") or [])
        if route_boundary_match:
            reasons.append(_route_boundary_review_reason(route_boundary_match))
        elif not spatial_assignment or not spatial_assignment.get("reasons"):
            reasons.append("block assignment requires GPS/GIS classification")
    if capture_date is None:
        reasons.append("capture date requires metadata extraction or review")
    status = (
        "needs_review"
        if reasons or classification.get("confidence") == "needs_review"
        else "ready"
    )
    destination_prefix = sorting_destination_prefix(
        sorted_prefix,
        block_id=block_id,
        capture_date=capture_date,
        source=source,
        set_name=set_name,
    )
    return {
        "status": status,
        "destination_prefix": destination_prefix,
        "destination_uri": _s3_uri(bucket, destination_prefix),
        "block_id": block_id,
        **({"block_alias": block_alias(block_id)} if block_id else {}),
        "capture_date": capture_date,
        "source": source,
        "set_name": set_name,
        "reasons": reasons,
    }


__all__ = ["build_sorting_candidate"]
