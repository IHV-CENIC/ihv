"""Detect duplicate report set IDs for review and approval lineage."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from ingestion.contracts.report_sets import report_relative_set_path, report_set_id
from ingestion.contracts.sorting_candidates import sorting_candidate


def duplicate_set_contexts(
    items: Sequence[Mapping[str, Any]],
) -> dict[int, dict[str, Any]]:
    """Return duplicate-set metadata keyed by original item index."""

    groups: dict[str, list[tuple[int, Mapping[str, Any]]]] = {}
    for index, item in enumerate(items):
        set_id = report_set_id(item)
        if set_id:
            groups.setdefault(set_id, []).append((index, item))

    contexts: dict[int, dict[str, Any]] = {}
    for set_id, entries in groups.items():
        if len(entries) < 2:
            continue
        ordered = sorted(
            entries,
            key=lambda entry: (report_relative_set_path(entry[1]), entry[0]),
        )
        paths = [report_relative_set_path(item) for _, item in ordered]
        block_ids = [_accepted_block_id(item) for _, item in ordered]
        same_block = all(block_ids) and len(set(block_ids)) == 1
        duplicate_block_id = block_ids[0] if same_block else ""
        classification = _duplicate_classification([item for _, item in ordered])
        for duplicate_index, (item_index, _) in enumerate(ordered, start=1):
            contexts[item_index] = {
                "duplicate_set_id": set_id,
                "duplicate_set_count": len(ordered),
                "duplicate_set_index": duplicate_index,
                "duplicate_set_same_block": same_block,
                "duplicate_set_block_id": duplicate_block_id,
                "duplicate_set_paths": paths,
                "duplicate_classification": classification,
            }
    return contexts


def duplicate_review_row_id(
    *,
    set_id: str,
    relative_set_path: str,
    duplicate_context: Mapping[str, Any] | None,
) -> str:
    """Return a stable review row id that stays unique for duplicate set IDs."""

    if duplicate_context:
        path_or_index = relative_set_path or str(duplicate_context.get("duplicate_set_index"))
        return f"{set_id}::path::{path_or_index}"
    return set_id


def duplicate_copy_tags(
    duplicate_context: Mapping[str, Any] | None,
) -> dict[str, str]:
    """Return S3 object tags that make duplicate-set moves auditable."""

    if not duplicate_context:
        return {}
    return {
        "ihv:duplicate-set-id": str(duplicate_context.get("duplicate_set_id") or ""),
        "ihv:duplicate-set-index": str(duplicate_context.get("duplicate_set_index") or ""),
        "ihv:duplicate-set-count": str(duplicate_context.get("duplicate_set_count") or ""),
        "ihv:duplicate-same-block": (
            "true" if duplicate_context.get("duplicate_set_same_block") else "false"
        ),
        "ihv:duplicate-classification": str(
            duplicate_context.get("duplicate_classification") or ""
        ),
    }


def _duplicate_classification(items: Sequence[Mapping[str, Any]]) -> str:
    """Distinguish tracked relation copies from untracked duplicate candidates."""

    if any(item.get("split_from_set_id") for item in items):
        return "tracked_split"
    for item in items:
        metadata = item.get("extracted_metadata")
        if not isinstance(metadata, Mapping):
            continue
        if metadata.get("split_from_set_id"):
            return "tracked_split"
        combinations = metadata.get("combination_candidates")
        if isinstance(combinations, list) and combinations:
            return "tracked_combination"
    inventories = [_media_inventory(item) for item in items]
    if inventories and all(inventory == inventories[0] for inventory in inventories[1:]):
        return "true_duplicate_candidate"
    return "untracked_set_id_collision"


def _media_inventory(item: Mapping[str, Any]) -> tuple[tuple[str, int, str], ...]:
    """Return stable name, size, and ETag evidence for one report set."""

    inventory = []
    for file_item in item.get("files") or []:
        if not isinstance(file_item, Mapping):
            continue
        relative_path = str(file_item.get("relative_path") or "")
        inventory.append(
            (
                relative_path.rsplit("/", 1)[-1],
                int(file_item.get("size") or 0),
                str(file_item.get("etag") or ""),
            )
        )
    return tuple(sorted(inventory))


def _accepted_block_id(item: Mapping[str, Any]) -> str:
    """Return the accepted or candidate block used to compare duplicate sets."""

    candidate = sorting_candidate(item)
    if candidate.get("block_id"):
        return str(candidate.get("block_id") or "")
    metadata = item.get("extracted_metadata")
    if not isinstance(metadata, Mapping):
        return ""
    spatial = metadata.get("spatial_assignment")
    if not isinstance(spatial, Mapping):
        return ""
    return str(spatial.get("block_id") or spatial.get("suggested_block_id") or "")


__all__ = [
    "duplicate_copy_tags",
    "duplicate_review_row_id",
    "duplicate_set_contexts",
]
