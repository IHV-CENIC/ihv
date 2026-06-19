"""Shared report envelopes for guarded S3 operation workflows."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Mapping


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


def s3_operation_report(
    operations: Sequence[Any],
    *,
    spec: S3OperationReportSpec,
    build_result: Callable[[Any], dict[str, Any]],
) -> dict[str, Any]:
    """Build the shared report envelope for guarded S3 operation requests."""

    selected = _limited_operations(operations, spec.max_operations)
    results = [build_result(operation) for operation in selected] if spec.trigger else []
    return {
        "schema_version": 1,
        spec.trigger_key: spec.trigger,
        spec.execute_key: spec.execute,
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


def _limited_operations(
    operations: Sequence[Any],
    max_operations: int,
) -> Sequence[Any]:
    """Return operations selected by a max-operation limit."""

    limit = max_operations if max_operations > 0 else len(operations)
    return operations[:limit]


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
        "dry_run_operation_count": sum(
            1 for item in results if item["status"] == "dry_run"
        ),
        "failed_operation_count": sum(1 for item in results if item["status"] == "failed"),
        "skipped_operation_count": len(operations) - len(selected),
    }


__all__ = ["S3OperationReportSpec", "s3_operation_report"]
