"""Shared report envelopes for guarded S3 operation workflows."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Mapping, TypeVar


_Operation = TypeVar("_Operation")


@dataclass(frozen=True)
class S3OperationReportSpec:
    """Envelope settings for guarded S3 operation reports."""

    total_count_key: str
    trigger_key: str
    trigger: bool
    execute_key: str
    execute: bool
    max_operations: int
    success_status: str
    worker_count: int = 1


def s3_operation_report(
    operations: Sequence[Any],
    *,
    spec: S3OperationReportSpec,
    build_result: Callable[[Any], dict[str, Any]],
) -> dict[str, Any]:
    """Build the shared report envelope for guarded S3 operation requests."""

    selected = limited_operations(operations, spec.max_operations)
    results = (
        _build_operation_results(
            selected,
            build_result,
            worker_count=spec.worker_count,
        )
        if spec.trigger
        else []
    )
    return {
        "schema_version": 1,
        spec.trigger_key: spec.trigger,
        spec.execute_key: spec.execute,
        "worker_count": max(1, spec.worker_count),
        "summary": _s3_operation_summary(
            operations,
            selected,
            results,
            total_count_key=spec.total_count_key,
            triggered=spec.trigger,
            success_status=spec.success_status,
        ),
        "operations": results,
    }


def limited_operations(
    operations: Sequence[_Operation],
    max_operations: int,
) -> list[_Operation]:
    """Return the stable operation prefix selected by a maximum count.

    Args:
        operations: Operations in their deterministic report order.
        max_operations: Positive maximum count; nonpositive values mean unlimited.

    Returns:
        Selected operations as a list in their original order.
    """

    limit = max_operations if max_operations > 0 else len(operations)
    return list(operations[:limit])


def _build_operation_results(
    operations: Sequence[Any],
    build_result: Callable[[Any], dict[str, Any]],
    *,
    worker_count: int,
) -> list[dict[str, Any]]:
    """Build operation result rows, preserving operation order."""

    workers = max(1, worker_count)
    if workers == 1 or len(operations) <= 1:
        return [build_result(operation) for operation in operations]
    with ThreadPoolExecutor(max_workers=workers) as executor:
        return list(executor.map(build_result, operations))


def _s3_operation_summary(
    operations: Sequence[Any],
    selected: Sequence[Any],
    results: Sequence[Mapping[str, Any]],
    *,
    total_count_key: str,
    triggered: bool,
    success_status: str,
) -> dict[str, int]:
    """Build status counts shared by guarded S3 operation reports."""

    return {
        total_count_key: len(operations),
        "selected_operation_count": len(selected) if triggered else 0,
        "executed_operation_count": sum(
            1 for item in results if item["status"] == success_status
        ),
        "dry_run_operation_count": sum(1 for item in results if item["status"] == "dry_run"),
        "failed_operation_count": sum(1 for item in results if item["status"] == "failed"),
        "skipped_operation_count": len(operations) - len(selected),
    }


__all__ = ["S3OperationReportSpec", "limited_operations", "s3_operation_report"]
