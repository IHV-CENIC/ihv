"""Clone and update sorting candidates for operator review actions.

This owner retains JSON-style payload cloning plus reviewed-block destination mutation. The
top-level decision loop and split-child materialization consume these operations directly.
"""

from __future__ import annotations

import json
from typing import Any, Mapping

from map.ingestion.review_decisions import review_path_segment
from scripts.s3_uri import s3_uri as _s3_uri


def clone_review_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Return a JSON-style deep copy of review-action payload data.

    Args:
        payload: JSON-serializable review report or set record.

    Returns:
        Detached mutable payload containing only JSON-compatible values.

    Raises:
        TypeError: If ``payload`` contains values that cannot be JSON-serialized.
    """

    return json.loads(json.dumps(payload))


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

    candidate["block_id"] = block_id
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
        root_parts = parts[: max(0, date_index - 1)]
    else:
        root_parts = ["IHV", "SORTED"]
    return (
        "/".join(
            [
                *root_parts,
                review_path_segment(block_id),
                review_path_segment(capture_date or "unknown-date"),
                review_path_segment(source or "unknown-source"),
                review_path_segment(set_name or "unknown-set"),
            ]
        )
        + "/"
    )


__all__ = ["apply_block_override", "clone_review_payload"]
