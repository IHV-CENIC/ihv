"""Run approved review-action copies through one guarded lifecycle.

Own selection, lineage-marker prerequisites, source grouping, bounded concurrency,
verified-copy-before-delete policy and stable report assembly. Storage operations,
rollback, result formatting and artifact persistence keep independent owners."""

from __future__ import annotations
from typing import Any, Mapping
from ingestion.review_action_copy_report import (
    copy_move_summary as _copy_move_summary,
    copy_result_row as _copy_result_row,
)
from ingestion.s3_operation_reports import limited_operations as _limited_operations
from ingestion.sorting_approval_candidates import approved_candidates as _approved_candidates
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import os
from ingestion.review_action_s3_destinations import operation_size as _operation_size
from ingestion.review_action_s3_operations import (
    execute_copy_operation as _execute_copy_operation,
    execute_generated_text_object as _execute_generated_text_object,
    execute_source_delete as _execute_source_delete,
)
from storage.s3_object_metadata import normalize_s3_etag as _normalize_s3_etag
from collections import Counter


def run_copy_tagging_request(
    approval_plan: Mapping[str, Any],
    *,
    trigger_copy_tagging: bool,
    execute_copy_tagging: bool,
    max_copy_operations: int = 0,
    endpoint_url: str | None = None,
) -> dict[str, Any]:
    """Build a copy/tagging report from approved sorting candidates.

    Only candidates whose ``approval.status`` is ``approved`` contribute operations. When the
    trigger flag is disabled, the report records the approved operation count but does not emit
    operation rows. When the trigger is enabled and execution is disabled, selected operations
    are returned as dry-run rows. Executed rows copy every selected destination for a source
    key first, then delete that source key once all of its selected destinations are verified.

    Args:
        approval_plan: Approval manifest produced by the sorting approval workflow.
        trigger_copy_tagging: Whether to include selected operation rows in the report.
        execute_copy_tagging: Whether selected rows should call boto3 instead of staying
            in dry-run status.
        max_copy_operations: Maximum selected operations; ``0`` means no explicit limit.
        endpoint_url: Optional S3-compatible endpoint URL passed to boto3.

    Returns:
        Report payload containing trigger flags, operation rows, and summary counts for
        approved, selected, copied, dry-run, failed, and skipped operations.
    """

    approved = _approved_candidates(approval_plan.get("approval_candidates", []))
    operations = [
        (candidate, operation)
        for candidate in approved
        for operation in candidate.get("copy_operations", [])
    ]
    generated_objects = [
        (candidate, item)
        for candidate in approved
        for item in candidate.get("generated_objects", [])
    ]
    selected = _limited_operations(operations, max_copy_operations)
    worker_count = _copy_worker_count(execute_copy_tagging)
    selected_generated = _selected_generated_objects(
        generated_objects,
        operations=operations,
        selected=selected,
    )
    generated_results = _generated_object_results(
        selected_generated if trigger_copy_tagging else [],
        execute=execute_copy_tagging,
        endpoint_url=endpoint_url,
    )
    marker_failure = next(
        (item for item in generated_results if item.get("status") == "failed"),
        None,
    )
    if not trigger_copy_tagging:
        results: list[dict[str, Any]] = []
    elif marker_failure is not None:
        results = [
            _copy_result_row(
                index,
                candidate,
                operation,
                status="failed",
                error=(
                    "lineage marker prerequisite failed: "
                    f"{marker_failure.get('error') or marker_failure.get('destination_key')}"
                ),
            )
            for index, (candidate, operation) in enumerate(selected)
        ]
    elif not execute_copy_tagging:
        results = [
            _copy_result_row(index, candidate, operation, status="dry_run")
            for index, (candidate, operation) in enumerate(selected)
        ]
    else:
        results = _execute_copy_move_groups(
            selected,
            all_operations=operations,
            endpoint_url=endpoint_url,
            worker_count=worker_count,
        )
    summary = _copy_move_summary(
        operations,
        selected,
        results,
        triggered=trigger_copy_tagging,
    )
    summary.update(
        {
            "approved_generated_object_count": len(generated_objects),
            "selected_generated_object_count": (
                len(selected_generated) if trigger_copy_tagging else 0
            ),
            "written_generated_object_count": sum(
                item.get("status") in {"written", "already_present"}
                for item in generated_results
            ),
            "dry_run_generated_object_count": sum(
                item.get("status") == "dry_run" for item in generated_results
            ),
            "failed_generated_object_count": sum(
                item.get("status") == "failed" for item in generated_results
            ),
        }
    )
    return {
        "schema_version": 1,
        "trigger_copy_tagging": trigger_copy_tagging,
        "execute_copy_tagging": execute_copy_tagging,
        "worker_count": max(1, worker_count),
        "summary": summary,
        "operations": results,
        "generated_objects": generated_results,
    }


def _selected_generated_objects(
    generated_objects: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    *,
    operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    selected: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
) -> list[tuple[Mapping[str, Any], Mapping[str, Any]]]:
    """Select markers only when every media operation for their candidate is selected.

    Args:
        generated_objects: Approved candidate and generated-object pairs.
        operations: Full approved copy-operation list.
        selected: Copy operations selected after limiting.

    Returns:
        Generated-object pairs whose candidate has no unselected media operation.
    """

    all_counts: dict[str, int] = {}
    selected_counts: dict[str, int] = {}
    for candidate, _operation in operations:
        set_id = str(candidate.get("set_id") or "")
        all_counts[set_id] = all_counts.get(set_id, 0) + 1
    for candidate, _operation in selected:
        set_id = str(candidate.get("set_id") or "")
        selected_counts[set_id] = selected_counts.get(set_id, 0) + 1
    return [
        (candidate, item)
        for candidate, item in generated_objects
        if all_counts.get(str(candidate.get("set_id") or ""), 0)
        == selected_counts.get(str(candidate.get("set_id") or ""), -1)
    ]


def _generated_object_results(
    items: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    *,
    execute: bool,
    endpoint_url: str | None,
) -> list[dict[str, Any]]:
    """Plan or write lineage markers before any source media can move.

    Args:
        items: Approved candidate and generated-object pairs in manifest order.
        execute: Whether to write markers or return dry-run rows.
        endpoint_url: Optional S3-compatible endpoint URL.

    Returns:
        Marker result rows preserving input order. Execution failures become ``failed`` rows
        instead of escaping the report boundary.
    """

    results = []
    for candidate, item in items:
        result = {
            "set_id": candidate.get("set_id"),
            "destination_key": item.get("destination_key"),
            "relation_type": item.get("relation_type"),
            "status": "dry_run",
        }
        if execute:
            try:
                result["status"] = _execute_generated_text_object(
                    str((candidate.get("destination") or {}).get("bucket") or ""),
                    str(item.get("destination_key") or ""),
                    str(item.get("content") or ""),
                    str(item.get("content_type") or "text/plain; charset=utf-8"),
                    endpoint_url,
                )
            except Exception as exc:
                result.update({"status": "failed", "error": str(exc)})
        results.append(result)
    return results


def _copy_worker_count(execute_copy_tagging: bool) -> int:
    """Load the bounded worker count for executable copy/tagging groups.

    Args:
        execute_copy_tagging: Whether this report will perform S3 mutations.

    Returns:
        One for dry runs; otherwise the positive configured worker count, using four when the
        environment value is absent or invalid.
    """

    if not execute_copy_tagging:
        return 1
    default_workers = "4"
    try:
        workers = int(os.environ.get("MAP_REVIEW_ACTION_COPY_WORKERS", default_workers))
    except ValueError:
        return int(default_workers)
    return max(1, workers)


def _execute_copy_move_groups(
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
    group: Mapping[str, Any],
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
    items = list(group.get("items") or [])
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
    if not bool(group.get("delete_source")):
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


__all__ = ["run_copy_tagging_request"]
