"""Plan approved combination lineage-marker writes without moving media."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from map.ingestion.sorted_mismatch_contracts import SortedMismatchS3Root

if TYPE_CHECKING:
    from map.ingestion.sorted_mismatch_plan_builder import _SortedMismatchPlanState


def add_combination_marker_plan(
    row: dict[str, str],
    *,
    root: SortedMismatchS3Root,
    state: _SortedMismatchPlanState,
) -> None:
    """Add one reviewed reciprocal combo marker as a generated object."""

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
    destination_prefix = f"{root.prefix}/{relative_path}/"
    destination_key = f"{destination_prefix}{file_name}"
    existing = next(
        (
            item
            for item in state.generated_objects
            if item["destination_key"] == destination_key
        ),
        None,
    )
    if existing and existing["content"] != content:
        raise RuntimeError(f"planned generated-object collision: {destination_key}")
    if not existing:
        state.generated_objects.append(
            {
                "content": content,
                "content_type": "text/plain; charset=utf-8",
                "destination_key": destination_key,
                "relation_type": "combination",
            }
        )
    state.destination_prefixes.add(destination_prefix)


__all__ = ["add_combination_marker_plan"]
