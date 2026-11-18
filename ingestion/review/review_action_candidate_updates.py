"""Update sorting candidates for operator review actions.

This owner retains reviewed-block destination mutation. The top-level decision loop and
split-child materialization consume that operation directly.
"""

from __future__ import annotations

from typing import Any, Mapping

from ingestion.review.review_decisions import review_path_segment
from ingestion.storage.prefixes import sorted_location_prefix, sorted_route_set_prefix
from ingestion.spatial.spatial_capture_boundary_policy import UAV_SOURCE_TOKENS
from ingestion.spatial.spatial_boundary_labels import (
    is_big_route_boundary,
    route_boundary_metadata,
    canonical_block_id,
    block_alias,
)
from storage.s3.s3_uri import s3_uri as _s3_uri


def apply_block_override(
    item: dict[str, Any],
    candidate: dict[str, Any],
    block_id: str,
    reviewed_by: str | None,
    notes: str | None,
) -> None:
    """Apply one reviewed block override to a sorting candidate in place.

    Args:
        item: Mutable set entry that owns the candidate and bucket metadata.
        candidate: Mutable sorting candidate to update.
        block_id: Reviewed destination block ID.
        reviewed_by: Optional operator identity.
        notes: Optional operator notes.
    """

    candidate.pop("route_boundary_id", None)
    candidate.pop("route_alias", None)
    block_id = canonical_block_id(block_id)
    candidate["block_id"] = block_id
    candidate["block_alias"] = block_alias(block_id)
    candidate["destination_prefix"] = _destination_prefix_with_block(candidate, block_id)
    bucket = str(item.get("bucket") or (item.get("source") or {}).get("bucket") or "")
    candidate["destination_uri"] = _s3_uri(bucket, candidate["destination_prefix"])
    candidate["status"] = "ready"
    candidate["reasons"] = []
    candidate["operator_review"] = {
        "action": "set_block",
        "block_id": block_id,
        "reviewed_by": reviewed_by,
        "notes": notes or "",
    }


def _destination_prefix_with_block(candidate: Mapping[str, Any], block_id: str) -> str:
    """Return a sorted destination prefix with the reviewed block substituted.

    Args:
        candidate: Sorting candidate with optional capture and destination fields.
        block_id: Reviewed block ID to insert into the destination path.

    Returns:
        Normalized sorted destination prefix ending with a slash.
    """

    prefix = str(candidate.get("destination_prefix") or "").strip("/")
    capture_date = str(candidate.get("capture_date") or "").strip()
    source = str(candidate.get("source") or "").strip()
    set_name = str(candidate.get("set_name") or "").strip()
    parts = prefix.split("/") if prefix else []
    if capture_date in parts:
        date_index = parts.index(capture_date)
        if "UGCS" in parts[:date_index]:
            root_parts = [*parts[: parts.index("UGCS")], "BLOCKS"]
        else:
            root_parts = parts[: max(0, date_index - 1)]
    else:
        root_parts = ["IHV", "SORTED"]
    return (
        "/".join(
            [
                *sorted_location_prefix("/".join(root_parts), block_id).strip("/").split("/"),
                review_path_segment(capture_date or "unknown-date"),
                review_path_segment(source or "unknown-source"),
                review_path_segment(set_name or "unknown-set"),
            ]
        )
        + "/"
    )


def apply_route_override(
    item: dict[str, Any],
    candidate: dict[str, Any],
    route_boundary_id: str,
    reviewed_by: str | None,
    notes: str | None,
) -> None:
    """Apply an explicit UAV route review while preserving separate block identity."""

    source = str(candidate.get("source") or "").lower()
    if source not in UAV_SOURCE_TOKENS:
        raise ValueError("UGCS destinations require an M3M or Mini capture")
    if source != "m3m" and is_big_route_boundary(route_boundary_id):
        raise ValueError("Big UGCS destinations require an M3M capture")
    capture_date = str(candidate.get("capture_date") or "")
    set_name = str(candidate.get("set_name") or "")
    prefix = str(candidate.get("destination_prefix") or "")
    if "/SORTED/" not in prefix:
        raise ValueError("UGCS destinations require a canonical sorted prefix")
    root = prefix.split("/SORTED/", 1)[0]
    destination = sorted_route_set_prefix(
        route_boundary_id, capture_date, source, set_name, root=root
    )
    candidate.pop("block_alias", None)
    candidate.update(
        {
            "block_id": None,
            **route_boundary_metadata(route_boundary_id),
            "destination_prefix": destination,
            "destination_uri": _s3_uri(str(item.get("bucket") or ""), destination),
            "status": "ready",
            "reasons": [],
            "operator_review": {
                "action": "set_route",
                **route_boundary_metadata(route_boundary_id),
                "reviewed_by": reviewed_by,
                "notes": notes or "",
            },
        }
    )


__all__ = ["apply_block_override", "apply_route_override"]
