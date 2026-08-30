"""Materialize operator-reviewed split children from safe media plans.

This owner validates the reviewed block set against route-footprint planning, selects each
child's media and duplicated sidecars, records lineage markers, and prepares the child sorting
candidate. Top-level ignore, override, and rejection routing remains in
``review_action_updates``.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from map.ingestion import review_action_candidate_updates as _candidate_updates
from map.ingestion.report_sets import report_relative_set_path, report_set_id
from map.ingestion.review_decisions import split_review_set_id
from map.ingestion.sorting_candidates import mutable_sorting_candidate
from map.ingestion.sorted_split_candidate_plan import build_split_candidate_plan
from scripts.json_helpers import clone_json_object


def split_set_candidates(
    item: Mapping[str, Any],
    block_ids: Sequence[str],
    reviewed_by: str | None,
    notes: str | None,
) -> list[dict[str, Any]]:
    """Create one ready copy/tagging candidate per reviewed block assignment.

    Args:
        item: Source set entry to duplicate for each split block.
        block_ids: Reviewed block IDs that should each receive a candidate.
        reviewed_by: Optional operator identity.
        notes: Optional operator notes.

    Returns:
        Split set entries with generated IDs, lineage metadata, and ready candidates.

    Raises:
        TypeError: If ``item`` cannot be cloned as JSON payload data.
        ValueError: If the route plan is unsafe, block choices differ, or media is missing.
    """

    extracted = item.get("extracted_metadata")
    extracted = extracted if isinstance(extracted, Mapping) else {}
    split_candidate = extracted.get("split_candidate")
    split_candidate = split_candidate if isinstance(split_candidate, Mapping) else {}
    files = [file for file in item.get("files") or [] if isinstance(file, Mapping)]
    plan = build_split_candidate_plan(item, split_candidate, files)
    if plan.get("status") != "ready":
        raise ValueError(
            "operator split requires a ready route-footprint media plan: "
            f"{plan.get('status') or 'missing_split_candidate'}"
        )
    plan_by_block = {
        str(block_plan.get("block_id") or ""): block_plan
        for block_plan in plan.get("blocks") or []
        if isinstance(block_plan, Mapping)
    }
    requested_blocks = [
        str(block_id).strip() for block_id in block_ids if str(block_id).strip()
    ]
    if set(requested_blocks) != set(plan_by_block):
        raise ValueError(
            "reviewed split blocks do not match route-footprint plan: "
            f"requested={sorted(set(requested_blocks))}, planned={sorted(plan_by_block)}"
        )

    split_items = []
    for block in requested_blocks:
        block_plan = plan_by_block[block]
        split_item = clone_json_object(item)
        original_set_id = report_set_id(item)
        split_item["set_id"] = split_review_set_id(original_set_id, block)
        split_item["split_from_set_id"] = original_set_id
        split_item["split_block_id"] = block
        selected_paths = {
            str(path)
            for key in ("media_relative_paths", "sidecar_relative_paths")
            for path in block_plan.get(key) or []
            if str(path)
        }
        split_item["files"] = [
            file
            for file in split_item.get("files") or []
            if str(file.get("relative_path") or "") in selected_paths
        ]
        if len(split_item["files"]) != len(selected_paths):
            raise ValueError(f"split plan references missing media for block {block}")
        split_item["object_count"] = len(split_item["files"])
        split_item["total_size"] = sum(
            int(file.get("size") or 0) for file in split_item["files"]
        )
        split_item["lineage_marker_files"] = [
            dict(marker)
            for marker in block_plan.get("lineage_marker_files") or []
            if isinstance(marker, Mapping)
        ]
        split_metadata = dict(
            split_item.get("extracted_metadata")
            if isinstance(split_item.get("extracted_metadata"), Mapping)
            else {}
        )
        split_metadata["set_lineage"] = {
            "relation_type": "split",
            "source_set_id": original_set_id,
            "source_relative_set_path": report_relative_set_path(item),
            "destination_block": block,
        }
        split_item["extracted_metadata"] = split_metadata
        candidate = mutable_sorting_candidate(split_item)
        _candidate_updates.apply_block_override(
            split_item,
            candidate,
            block,
            reviewed_by,
            notes,
        )
        candidate["operator_review"] = {
            "action": "split_block",
            "block_id": block,
            "reviewed_by": reviewed_by,
            "notes": notes or "",
            "split_from_set_id": original_set_id,
        }
        split_items.append(split_item)
    return split_items


__all__ = ["split_set_candidates"]
