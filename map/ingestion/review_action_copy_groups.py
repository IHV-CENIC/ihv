"""Group review-action copy operations before copy/delete execution."""

from __future__ import annotations

from collections import Counter
from typing import Any, Mapping

from map.ingestion.review_action_s3_destinations import operation_size

CopyOperation = tuple[Mapping[str, Any], Mapping[str, Any]]


def copy_move_groups(
    selected: list[CopyOperation],
    all_operations: list[CopyOperation],
) -> list[dict[str, Any]]:
    """Group selected copy operations by source key in first-seen order.

    Args:
        selected: Copy operations selected for execution after max-operation limiting.
        all_operations: Full approved operation list before selection.

    Returns:
        Group dictionaries with source-key metadata and operation tuples. ``delete_source`` is
        true only when every approved operation for that source key is selected.
    """

    total_counts = Counter(_source_key(operation) for _, operation in all_operations)
    selected_counts = Counter(_source_key(operation) for _, operation in selected)
    duplicate_destination_keys = _same_size_duplicate_destination_keys(all_operations)
    grouped: dict[str, dict[str, Any]] = {}
    for index, (candidate, operation) in enumerate(selected):
        source_key = _source_key(operation)
        operation = _operation_with_duplicate_destination_allowance(
            operation,
            duplicate_destination_keys,
        )
        if source_key not in grouped:
            grouped[source_key] = {
                "source_key": source_key,
                "delete_source": selected_counts[source_key] == total_counts[source_key],
                "items": [],
            }
        grouped[source_key]["items"].append((index, candidate, operation))
    return list(grouped.values())


def _source_key(operation: Mapping[str, Any]) -> str:
    """Return the source key for grouping copy operations."""

    return str(operation.get("source_key") or "")


def _same_size_duplicate_destination_keys(
    operations: list[CopyOperation],
) -> set[str]:
    """Return destination keys fed by multiple approved sources with matching sizes."""

    sizes_by_destination: dict[str, set[int]] = {}
    counts: Counter[str] = Counter()
    for _, operation in operations:
        destination_key = str(operation.get("destination_key") or "")
        if not destination_key:
            continue
        size = operation_size(operation)
        if size is None:
            continue
        counts[destination_key] += 1
        sizes_by_destination.setdefault(destination_key, set()).add(size)
    return {
        destination_key
        for destination_key, sizes in sizes_by_destination.items()
        if counts[destination_key] > 1 and len(sizes) == 1
    }


def _operation_with_duplicate_destination_allowance(
    operation: Mapping[str, Any],
    duplicate_destination_keys: set[str],
) -> Mapping[str, Any]:
    """Mark same-size duplicate destination operations for idempotent move cleanup."""

    if str(operation.get("destination_key") or "") not in duplicate_destination_keys:
        return operation
    return {
        **operation,
        "allow_existing_destination_size_match": True,
    }


__all__ = ["CopyOperation", "copy_move_groups"]
