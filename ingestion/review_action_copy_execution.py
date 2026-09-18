"""Execute grouped review-action marker writes and verified S3 copy/delete mutations."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from functools import partial
import os
from typing import Any, Mapping

from ingestion.review_action_copy_groups import (
    CopyOperation as _CopyOperation,
    copy_move_groups as _copy_move_groups,
)
from ingestion.review_action_copy_report import copy_result_row as _copy_result_row
from ingestion.review_action_s3_destinations import operation_size as _operation_size
from ingestion.review_action_s3_operations import (
    execute_copy_operation as _execute_copy_operation,
    execute_generated_text_object as _execute_generated_text_object,
    execute_source_delete as _execute_source_delete,
)
from storage.s3_object_metadata import normalize_s3_etag as _normalize_s3_etag


def generated_object_results(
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


def copy_worker_count(execute_copy_tagging: bool) -> int:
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


def execute_copy_move_groups(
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


__all__ = [
    "copy_worker_count",
    "execute_copy_move_groups",
    "generated_object_results",
]
