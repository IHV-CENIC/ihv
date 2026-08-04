"""Build and execute copy/move reports for approved review actions.

The review-action workflow owns request parsing and rollback wiring. This module owns
copy/tagging report execution: limiting operations, executing grouped source-key copies, and
deleting sources after destinations are ready.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from functools import partial
import os
from typing import Any, Mapping

from map.ingestion.review_action_copy_groups import copy_move_groups
from map.ingestion.review_action_copy_report import copy_move_summary, copy_result_row
from map.ingestion.review_action_python_s3 import (
    execute_copy_operation_python_s3,
    execute_generated_text_object_python_s3,
    execute_source_delete_python_s3,
)
from map.ingestion.review_action_s3_destinations import operation_size
from scripts.s3_object_metadata import normalize_s3_etag


def copy_move_report(
    operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    generated_objects: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    *,
    trigger_copy_tagging: bool,
    execute_copy_tagging: bool,
    max_copy_operations: int,
    endpoint_url: str | None,
) -> dict[str, Any]:
    """Return the copy/move report envelope for approved source operations.

    Args:
        operations: Approved candidate and copy-operation pairs.
        trigger_copy_tagging: Whether selected operation rows should be emitted.
        execute_copy_tagging: Whether selected operation rows should execute boto3 S3 writes.
        max_copy_operations: Maximum selected operations; ``0`` means no explicit limit.
        endpoint_url: Optional S3-compatible endpoint URL.

    Returns:
        Copy/move report payload with trigger flags, worker count, summary counts, and rows.
    """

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
            copy_result_row(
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
            copy_result_row(index, candidate, operation, status="dry_run")
            for index, (candidate, operation) in enumerate(selected)
        ]
    else:
        results = _execute_copy_move_groups(
            selected,
            all_operations=operations,
            endpoint_url=endpoint_url,
            worker_count=worker_count,
        )
    summary = copy_move_summary(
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
    """Select markers only when all media operations for their candidate are selected."""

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
    """Plan or write lineage markers before any source media can move."""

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
                result["status"] = execute_generated_text_object_python_s3(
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
    """Return the bounded worker count for executable copy/tagging rows."""

    if not execute_copy_tagging:
        return 1
    default_workers = "4"
    try:
        workers = int(os.environ.get("MAP_REVIEW_ACTION_COPY_WORKERS", default_workers))
    except ValueError:
        return int(default_workers)
    return max(1, workers)


def _limited_operations(
    operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    max_operations: int,
) -> list[tuple[Mapping[str, Any], Mapping[str, Any]]]:
    """Return copy operations selected by the max-operation limit."""

    limit = max_operations if max_operations > 0 else len(operations)
    return operations[:limit]


def _execute_copy_move_groups(
    selected: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    *,
    all_operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    endpoint_url: str | None,
    worker_count: int,
) -> list[dict[str, Any]]:
    """Execute selected copy operations grouped by source key before source deletion."""

    groups = copy_move_groups(selected, all_operations)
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
    """Copy all destinations for one source key, then delete the source once."""

    copied_rows: list[dict[str, Any]] = []
    failed_rows: list[dict[str, Any]] = []
    items = list(group.get("items") or [])
    for index, candidate, operation in items:
        try:
            bucket = str((candidate.get("destination") or {}).get("bucket") or "")
            execution = execute_copy_operation_python_s3(
                bucket,
                str(operation.get("source_key") or ""),
                str(operation.get("destination_key") or ""),
                normalize_s3_etag(operation.get("source_etag")),
                operation_size(operation),
                dict(operation.get("copy_tags") or {}),
                endpoint_url,
                allow_size_only_destination=bool(
                    operation.get("allow_existing_destination_size_match")
                ),
            )
        except Exception as exc:
            failed_rows.append(
                copy_result_row(
                    index,
                    candidate,
                    operation,
                    status="failed",
                    error=str(exc),
                )
            )
            continue
        copied_rows.append(
            copy_result_row(
                index,
                candidate,
                operation,
                status="copied",
                destination_state=str(execution.get("destination_state") or "copied"),
            )
        )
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
        delete_status = execute_source_delete_python_s3(
            str((delete_candidate.get("destination") or {}).get("bucket") or ""),
            str(delete_operation.get("source_key") or ""),
            normalize_s3_etag(delete_operation.get("source_etag")),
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
