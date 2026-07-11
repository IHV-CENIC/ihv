"""Build and execute copy/move reports for approved review actions.

The review-action workflow owns request parsing and rollback wiring. This module owns
copy/tagging report execution: limiting operations, executing grouped source-key copies, and
deleting sources after destinations are ready.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from typing import Any, Mapping

from map.ingestion.review_action_copy_groups import copy_move_groups
from map.ingestion.review_action_copy_report import copy_move_summary, copy_result_row
from map.ingestion.review_action_cli_s3 import CommandRunner
from map.ingestion.review_action_s3_execution import (
    execute_copy_operation,
    execute_source_delete_operation,
)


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
            copy_result_row(index, candidate, operation, status="dry_run")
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
        "summary": copy_move_summary(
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
    default_workers = "8" if os.environ.get("MAP_REVIEW_ACTION_S3_RUNTIME") == "cli" else "4"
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

    groups = copy_move_groups(selected, all_operations)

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
