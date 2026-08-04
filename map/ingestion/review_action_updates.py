"""Apply normalized operator review decisions to intake-report candidates.

This module owns the in-memory mutation step between parsed operator decisions and the
approval-manifest writer. It keeps review status, reviewed block destinations, split-block
candidate generation, and ``operator_review`` metadata out of the file-oriented workflow
orchestrator.
"""

from __future__ import annotations

import json
from typing import Any, Mapping, Sequence

from map.ingestion.report_sets import report_relative_set_path, report_set_id
from map.ingestion.review_decisions import review_path_segment, split_review_set_id
from map.ingestion.sorting_candidates import mutable_sorting_candidate
from map.ingestion.sorted_split_candidate_plan import build_split_candidate_plan


def _json_clone(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Return a JSON-style deep copy of review-action payload data."""

    return json.loads(json.dumps(payload))


def apply_review_actions(
    report: Mapping[str, Any],
    *,
    rejected_set_ids: Sequence[str] = (),
    ignored_set_ids: Sequence[str] = (),
    ignored_relative_set_paths: Sequence[str] = (),
    block_overrides: Mapping[str, str] | None = None,
    split_block_overrides: Mapping[str, Sequence[str]] | None = None,
    review_notes: Mapping[str, str] | None = None,
    reviewed_by: str | None = None,
) -> dict[str, Any]:
    """Return an intake report amended with operator review decisions.

    The returned report is a JSON-style deep copy of ``report``. Rejections mark candidates as
    rejected, block overrides update destination fields, and split overrides create one ready
    candidate per reviewed block assignment.

    Args:
        report: Intake report containing ``sets`` entries and optional sorting candidates.
        rejected_set_ids: Set IDs to mark rejected.
        ignored_set_ids: Set IDs to remove from the amended report.
        ignored_relative_set_paths: Exact relative set paths to remove from the amended report.
        block_overrides: Set-id to reviewed block-id mapping for single-block overrides.
        split_block_overrides: Set-id to reviewed block-id sequences for mixed-block splits.
        review_notes: Optional notes recorded under each candidate's ``operator_review`` field.
        reviewed_by: Optional operator identity recorded under review metadata.

    Returns:
        Amended intake-report dictionary suitable for approval-manifest generation.

    Raises:
        TypeError: If ``report`` contains values that cannot be JSON-serialized for the deep
            copy.

    Examples:
        >>> updated = apply_review_actions(
        ...     {"sets": [{"set_id": "set-a", "sorting_candidate": {"reasons": []}}]},
        ...     rejected_set_ids=["set-a"],
        ... )
        >>> updated["sets"][0]["sorting_candidate"]["status"]
        'rejected'
    """

    rejected = set(rejected_set_ids)
    ignored_ids = set(ignored_set_ids)
    ignored_paths = set(ignored_relative_set_paths)
    overrides = dict(block_overrides or {})
    splits = {set_id: list(blocks) for set_id, blocks in (split_block_overrides or {}).items()}
    notes = dict(review_notes or {})
    amended = _json_clone(report)
    amended_sets = []
    for item in amended.get("sets", []):
        set_id = report_set_id(item)
        relative_set_path = report_relative_set_path(item)
        if set_id in ignored_ids or relative_set_path in ignored_paths:
            continue
        candidate = mutable_sorting_candidate(item)
        if set_id in splits:
            amended_sets.extend(
                _split_set_candidates(
                    item,
                    splits[set_id],
                    reviewed_by,
                    notes.get(set_id),
                )
            )
            continue
        if set_id in overrides:
            _apply_block_override(
                item,
                candidate,
                overrides[set_id],
                reviewed_by,
                notes.get(set_id),
            )
        if set_id in rejected:
            candidate["status"] = "rejected"
            reasons = list(candidate.get("reasons") or [])
            reasons.append("operator rejected this sorting candidate")
            candidate["reasons"] = sorted(set(str(reason) for reason in reasons))
            candidate["operator_review"] = {
                "action": "reject",
                "reviewed_by": reviewed_by,
                "notes": notes.get(set_id, ""),
            }
        amended_sets.append(item)
    amended["sets"] = amended_sets
    if "review_queue" in amended:
        amended["review_queue"] = [
            item
            for item in amended.get("review_queue", [])
            if report_set_id(item) not in ignored_ids
            and report_relative_set_path(item) not in ignored_paths
        ]
    return amended


def _apply_block_override(
    item: dict[str, Any],
    candidate: dict[str, Any],
    block_id: str,
    reviewed_by: str | None,
    notes: str | None,
) -> None:
    """Apply one reviewed block override to a sorting candidate in place.

    The update marks the candidate ready, clears prior automatic review reasons, records the
    operator review metadata, and rebuilds destination fields from the reviewed block.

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
    candidate["destination_uri"] = f"s3://{bucket}/{candidate['destination_prefix']}"
    candidate["status"] = "ready"
    candidate["reasons"] = []
    candidate["operator_review"] = {
        "action": "set_block",
        "block_id": block_id,
        "reviewed_by": reviewed_by,
        "notes": notes or "",
    }


def _split_set_candidates(
    item: Mapping[str, Any],
    block_ids: Sequence[str],
    reviewed_by: str | None,
    notes: str | None,
) -> list[dict[str, Any]]:
    """Create one ready copy/tagging candidate per reviewed block assignment.

    Each generated item is a JSON-style deep copy with a synthetic split set ID and
    ``split_from_set_id`` metadata so approval and rollback manifests can still trace it back
    to the original capture set.

    Args:
        item: Source set entry to duplicate for each split block.
        block_ids: Reviewed block IDs that should each receive a candidate.
        reviewed_by: Optional operator identity.
        notes: Optional operator notes.

    Returns:
        Split set entries with generated set IDs, split metadata, and ready sorting
        candidates.

    Raises:
        TypeError: If ``item`` contains values that cannot be JSON-serialized for copying.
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
        split_item = _json_clone(item)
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
        _apply_block_override(split_item, candidate, block, reviewed_by, notes)
        candidate["operator_review"] = {
            "action": "split_block",
            "block_id": block,
            "reviewed_by": reviewed_by,
            "notes": notes or "",
            "split_from_set_id": original_set_id,
        }
        split_items.append(split_item)
    return split_items


def _destination_prefix_with_block(candidate: Mapping[str, Any], block_id: str) -> str:
    """Return a sorted destination prefix with the reviewed block substituted.

    Existing sorted prefixes keep their root before the capture-date segment. Incomplete
    candidates fall back to the canonical sorted block root and ``unknown-*`` path segments.

    Args:
        candidate: Sorting candidate that may already contain capture date, source, set name,
            and an existing destination prefix.
        block_id: Reviewed block ID to insert into the destination path.

    Returns:
        Normalized ``IHV/SORTED/BLOCKS/...`` destination prefix ending with a
        slash.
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
