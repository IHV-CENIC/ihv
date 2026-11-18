"""Execute approved source groups with verified copies before conditional deletion."""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial
from typing import Any, Mapping

from ingestion.review.review_action_copy_report import copy_result_row as _copy_result_row
from ingestion.review.review_action_s3_destinations import operation_size as _operation_size
from ingestion.review.review_action_s3_operations import (
    execute_copy_operation as _execute_copy_operation,
    execute_source_delete as _execute_source_delete,
)
from storage.s3.s3_object_metadata import normalize_s3_etag as _normalize_s3_etag


@dataclass(frozen=True)
class _CopyMoveGroup:
    """Keep indexed operations together with their complete-selection delete guard."""

    delete_source: bool
    items: list[tuple[int, Mapping[str, Any], Mapping[str, Any]]]


def execute_copy_moves(
    selected: list[_CopyOperation],
    *,
    all_operations: list[_CopyOperation],
    endpoint_url: str | None,
    worker_count: int,
) -> list[dict[str, Any]]:
    """Execute selected copy groups concurrently and restore stable operation order.

    General-purpose S3 has no native move operation: a move is a destination copy followed by
    a source delete, regardless of bucket versioning. Versioning makes that delete recoverable;
    it does not replace the copy/delete sequence. This owner verifies every selected
    destination before deleting the source.

    Each source is deleted only after all of its selected destinations are verified and only
    when selection includes every approved operation for that source.

    Args:
        selected: Copy operations selected after the report's maximum-operation limit.
        all_operations: Full approved operation list used to authorize source deletion.
        endpoint_url: Optional S3-compatible endpoint URL.
        worker_count: Maximum source groups executed concurrently.

    Returns:
        Copy/move result rows in original selected-operation order.
    """

    groups = _copy_move_groups(selected, all_operations)
    execute_group = partial(
        _execute_copy_move_group,
        endpoint_url=endpoint_url,
    )

    if max(1, worker_count) == 1 or len(groups) <= 1:
        grouped_results = [execute_group(group) for group in groups]
    else:
        with ThreadPoolExecutor(max_workers=max(1, worker_count)) as executor:
            grouped_results = list(executor.map(execute_group, groups))
    rows = [row for group_rows in grouped_results for row in group_rows]
    rows.sort(key=lambda item: int(item.pop("_operation_index")))
    return rows


def _execute_copy_move_group(
    group: _CopyMoveGroup,
    *,
    endpoint_url: str | None,
) -> list[dict[str, Any]]:
    """Copy every destination for one source and conditionally delete that source once.

    Args:
        group: Source-key group containing indexed candidate/operation tuples and its
            selection-completeness delete flag.
        endpoint_url: Optional S3-compatible endpoint URL.

    Returns:
        Result rows for the group. Copy or delete exceptions become failed rows; a partial
        selection or any copy failure keeps the source.
    """

    copied_rows: list[dict[str, Any]] = []
    failed_rows: list[dict[str, Any]] = []
    items = group.items
    for index, candidate, operation in items:
        try:
            bucket = str((candidate.get("destination") or {}).get("bucket") or "")
            execution = _execute_copy_operation(
                bucket,
                str(operation.get("source_key") or ""),
                str(operation.get("destination_key") or ""),
                _normalize_s3_etag(operation.get("source_etag")),
                _operation_size(operation),
                dict(operation.get("copy_tags") or {}),
                endpoint_url,
                allow_size_only_destination=bool(
                    operation.get("allow_existing_destination_size_match")
                ),
            )
        except Exception as exc:
            failed_rows.append(
                _copy_result_row(
                    index,
                    candidate,
                    operation,
                    status="failed",
                    error=str(exc),
                )
            )
            continue
        copied_rows.append(
            _copy_result_row(
                index,
                candidate,
                operation,
                status="copied",
                destination_state=str(execution.get("destination_state") or "copied"),
            )
        )
        if execution.get("verified_copy"):
            copied_rows[-1]["verified_copy"] = execution["verified_copy"]
    if failed_rows:
        return [
            {
                **row,
                "source_delete_status": "kept_after_copy_failure",
            }
            for row in copied_rows
        ] + failed_rows
    if not group.delete_source:
        return [
            {
                **row,
                "source_delete_status": "not_selected_for_delete",
            }
            for row in copied_rows
        ]
    try:
        _, delete_candidate, delete_operation = items[0]
        delete_status = _execute_source_delete(
            str((delete_candidate.get("destination") or {}).get("bucket") or ""),
            str(delete_operation.get("source_key") or ""),
            _normalize_s3_etag(delete_operation.get("source_etag")),
            endpoint_url,
        )
    except Exception as exc:  # pragma: no cover - fake boto3 client tests cover this.
        return [
            {
                **row,
                "status": "failed",
                "source_delete_status": "failed",
                "error": f"source delete failed after verified copy: {exc}",
            }
            for row in copied_rows
        ]
    return [
        {
            **row,
            "status": "moved",
            "source_delete_status": delete_status,
        }
        for row in copied_rows
    ]


_CopyOperation = tuple[Mapping[str, Any], Mapping[str, Any]]


def _copy_move_groups(
    selected: list[_CopyOperation],
    all_operations: list[_CopyOperation],
) -> list[_CopyMoveGroup]:
    """Group selected copy operations by source key in first-seen order.

    Args:
        selected: Copy operations selected for execution after max-operation limiting.
        all_operations: Full approved operation list before selection.

    Returns:
        Typed groups with indexed operation tuples. ``delete_source`` is
        true only when every approved operation for that source key is selected.
    """

    total_counts = Counter(_source_key(operation) for _, operation in all_operations)
    selected_counts = Counter(_source_key(operation) for _, operation in selected)
    duplicate_destination_keys = _same_size_duplicate_destination_keys(all_operations)
    grouped: dict[str, _CopyMoveGroup] = {}
    for index, (candidate, operation) in enumerate(selected):
        source_key = _source_key(operation)
        operation = _operation_with_duplicate_destination_allowance(
            operation,
            duplicate_destination_keys,
        )
        if source_key not in grouped:
            grouped[source_key] = _CopyMoveGroup(
                delete_source=selected_counts[source_key] == total_counts[source_key],
                items=[],
            )
        grouped[source_key].items.append((index, candidate, operation))
    return list(grouped.values())


def _source_key(operation: Mapping[str, Any]) -> str:
    """Return the source key for grouping copy operations."""

    return str(operation.get("source_key") or "")


def _same_size_duplicate_destination_keys(
    operations: list[_CopyOperation],
) -> set[str]:
    """Return destination keys fed by multiple approved operations with matching sizes."""

    sizes_by_destination: dict[str, set[int]] = {}
    counts: Counter[str] = Counter()
    for _, operation in operations:
        destination_key = str(operation.get("destination_key") or "")
        if not destination_key:
            continue
        size = _operation_size(operation)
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


__all__ = ["execute_copy_moves"]
