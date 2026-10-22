"""Plan approved combination lineage-marker writes without moving media."""

from __future__ import annotations

import json

from ingestion.sorted_mismatch_contracts import (
    SortedMismatchPlanningSession,
)
from ingestion.sorted_mismatch_generated_objects import record_generated_text_object


def add_combination_marker_plan(
    row: dict[str, str],
    *,
    state: SortedMismatchPlanningSession,
) -> None:
    """Add one reviewed reciprocal combination marker as a generated object.

    Args:
        row: Approved marker action, source path, and serialized marker evidence.
        state: Build session supplying the source root and generated-object accumulators.

    Raises:
        ValueError: If the approval, path, or marker payload is invalid.
        RuntimeError: If generated content conflicts at the same destination.
    """

    if str(row.get("review_action") or "") != "write_lineage_marker":
        raise ValueError("combination marker row is not approved for marker planning")
    relative_path = str(row.get("relative_set_path") or "").strip("/")
    if len(relative_path.split("/")) < 2:
        raise ValueError(f"invalid combination marker set path: {relative_path}")
    try:
        marker = json.loads(str(row.get("marker_plan_json") or "{}"))
    except json.JSONDecodeError as exc:
        raise ValueError("marker_plan_json is not valid JSON") from exc
    if not isinstance(marker, dict) or marker.get("relation_type") != "combination":
        raise ValueError("marker_plan_json is not a combination marker")
    if str(marker.get("relative_set_path") or "").strip("/") != relative_path:
        raise ValueError(f"combination marker path mismatch for {relative_path}")
    file_name = str(marker.get("file_name") or "").strip("/")
    content = str(marker.get("content") or "")
    if not file_name or "/" in file_name or not content:
        raise ValueError(f"invalid combination lineage marker for {relative_path}")
    destination_prefix = f"{state.root.prefix}/{relative_path}/"
    destination_key = f"{destination_prefix}{file_name}"
    record_generated_text_object(
        state.generated_objects,
        destination_key=destination_key,
        content=content,
        relation_type="combination",
    )
    state.destination_prefixes.add(destination_prefix)


__all__ = ["add_combination_marker_plan"]
