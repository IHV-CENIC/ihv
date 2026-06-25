"""Build and execute copy/move reports for approved review actions.

The public review-action facade owns request parsing and rollback wiring. This module owns
copy/tagging report execution: limiting operations, grouping source-key copies, allowing safe
duplicate-destination cleanup, deleting sources after destinations are ready, and summarizing
result rows.
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import os
from typing import Any, Mapping

from map.ingestion.review_action_s3_execution import (
    CommandRunner,
    execute_copy_operation,
    execute_source_delete_operation,
)

_MOVE_SUCCESS_STATUSES = {"copied", "moved"}


def copy_move_report(
    operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    *,
    trigger_copy_tagging: bool,
    execute_copy_tagging: bool,
    max_copy_operations: int,
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> dict[str, Any]:
    """Return the copy/move report envelope for approved source operations.

    Args:
        operations: Approved candidate and copy-operation pairs.
        trigger_copy_tagging: Whether selected operation rows should be emitted.
        execute_copy_tagging: Whether selected operation rows should execute S3 writes.
        max_copy_operations: Maximum selected operations; ``0`` means no explicit limit.
        endpoint_url: Optional S3-compatible endpoint URL.
        aws_cli: Optional AWS CLI executable path.
        runner: Optional command runner for tests or custom execution environments.

    Returns:
        Copy/move report payload with trigger flags, worker count, summary counts, and rows.
    """

    selected = _limited_operations(operations, max_copy_operations)
    worker_count = _copy_worker_count(execute_copy_tagging)
    if not trigger_copy_tagging:
        results: list[dict[str, Any]] = []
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
            aws_cli=aws_cli,
            runner=runner,
            worker_count=worker_count,
        )
    return {
        "schema_version": 1,
        "trigger_copy_tagging": trigger_copy_tagging,
        "execute_copy_tagging": execute_copy_tagging,
        "worker_count": max(1, worker_count),
        "summary": _copy_move_summary(
            operations,
            selected,
            results,
            triggered=trigger_copy_tagging,
        ),
        "operations": results,
    }


def _copy_worker_count(execute_copy_tagging: bool) -> int:
    """Return the bounded worker count for executable copy/tagging rows."""

    if not execute_copy_tagging:
        return 1
    default_workers = "16" if os.environ.get("MAP_REVIEW_ACTION_S3_RUNTIME") == "cli" else "32"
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
    aws_cli: str | None,
    runner: CommandRunner | None,
    worker_count: int,
) -> list[dict[str, Any]]:
    """Execute selected copy operations grouped by source key before source deletion."""

    groups = _copy_move_groups(selected, all_operations)

    def build_group_results(group: dict[str, Any]) -> list[dict[str, Any]]:
        return _execute_copy_move_group(
            group,
            endpoint_url=endpoint_url,
            aws_cli=aws_cli,
            runner=runner,
        )

    if max(1, worker_count) == 1 or len(groups) <= 1:
        grouped_results = [build_group_results(group) for group in groups]
    else:
        with ThreadPoolExecutor(max_workers=max(1, worker_count)) as executor:
            grouped_results = list(executor.map(build_group_results, groups))
    rows = [row for group_rows in grouped_results for row in group_rows]
    rows.sort(key=lambda item: int(item.pop("_operation_index")))
    return rows


def _copy_move_groups(
    selected: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    all_operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
) -> list[dict[str, Any]]:
    """Group selected copy operations by source key in first-seen order."""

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


def _execute_copy_move_group(
    group: Mapping[str, Any],
    *,
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> list[dict[str, Any]]:
    """Copy all destinations for one source key, then delete the source once."""

    copied_rows: list[dict[str, Any]] = []
    failed_rows: list[dict[str, Any]] = []
    items = list(group.get("items") or [])
    for index, candidate, operation in items:
        try:
            execution = execute_copy_operation(
                operation,
                candidate,
                endpoint_url,
                aws_cli,
                runner,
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
        delete_status = execute_source_delete_operation(
            delete_operation,
            delete_candidate,
            endpoint_url,
            aws_cli,
            runner,
        )
    except Exception as exc:  # pragma: no cover - exercised through tests with fake runners.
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


def _copy_result_row(
    operation_index: int,
    candidate: Mapping[str, Any],
    operation: Mapping[str, Any],
    *,
    status: str,
    destination_state: str | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    """Return one copy/move operation result row."""

    result = {
        "_operation_index": operation_index,
        "set_id": candidate.get("set_id"),
        "source_key": operation.get("source_key"),
        "source_etag": operation.get("source_etag"),
        "destination_key": operation.get("destination_key"),
        "status": status,
    }
    if destination_state:
        result["destination_state"] = destination_state
    if error:
        result["error"] = error
    return result


def _copy_move_summary(
    operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    selected: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    results: list[Mapping[str, Any]],
    *,
    triggered: bool,
) -> dict[str, int]:
    """Build copy/move status counts for guarded review-action execution."""

    return {
        "approved_operation_count": len(operations),
        "selected_operation_count": len(selected) if triggered else 0,
        "executed_operation_count": sum(
            1 for item in results if item["status"] in _MOVE_SUCCESS_STATUSES
        ),
        "moved_operation_count": sum(1 for item in results if item["status"] == "moved"),
        "copied_operation_count": sum(1 for item in results if item["status"] == "copied"),
        "dry_run_operation_count": sum(1 for item in results if item["status"] == "dry_run"),
        "failed_operation_count": sum(1 for item in results if item["status"] == "failed"),
        "skipped_operation_count": len(operations) - len(selected),
        "source_deleted_operation_count": sum(
            1 for item in results if item.get("source_delete_status") == "deleted"
        ),
        "source_already_absent_operation_count": sum(
            1 for item in results if item.get("source_delete_status") == "already_absent"
        ),
    }


def _source_key(operation: Mapping[str, Any]) -> str:
    """Return the source key for grouping copy operations."""

    return str(operation.get("source_key") or "")


def _same_size_duplicate_destination_keys(
    operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
) -> set[str]:
    """Return destination keys fed by multiple approved sources with matching sizes."""

    sizes_by_destination: dict[str, set[int]] = {}
    counts = Counter()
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


def _operation_size(operation: Mapping[str, Any]) -> int | None:
    """Return an operation size as an integer when it is available."""

    value = operation.get("size")
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
