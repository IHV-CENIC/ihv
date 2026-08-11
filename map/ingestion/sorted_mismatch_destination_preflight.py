"""Back up conflicting sorted-media destinations before correction execution.

This direct safety owner inventories every planned destination, preserves size-conflicting
objects and reserved lineage-marker keys under the run backup prefix, and returns the copy
repairs that the guarded executor must perform after prefix synchronization.
"""

from __future__ import annotations

from typing import Any as _Any

from map.ingestion import sorted_mismatch_s3_transport as _s3_transport
from map.ingestion import sorted_mismatch_s3_verification as _s3_verification
from map.ingestion.sorted_mismatch_contracts import (
    SortedMismatchCorrectionPlan as _SortedMismatchCorrectionPlan,
)
from map.ingestion.sorted_mismatch_contracts import same_size as _same_size
from map.ingestion.sorted_mismatch_execution_context import (
    SortedMismatchExecutionContext as _SortedMismatchExecutionContext,
)


def prepare_destination_conflicts(
    plan: _SortedMismatchCorrectionPlan,
    execution: _SortedMismatchExecutionContext,
) -> list[dict[str, _Any]]:
    """Back up conflicting destination objects and return required copy repairs.

    Args:
        plan: Approved correction plan containing ordinary and generated destinations.
        execution: S3 runtime, mutation mode, backup prefix, and report evidence.

    Returns:
        Planned ordinary-object copies whose existing destinations differ in size.
    """

    destination_objects = _s3_verification.destination_objects(
        plan.destination_prefixes,
        execution.root,
        execution.runtime,
    )
    copy_repairs = _prepare_copy_conflicts(
        plan.planned_by_dest_key,
        destination_objects,
        execution,
    )
    _prepare_generated_object_conflicts(
        plan.generated_objects,
        destination_objects,
        execution,
    )
    return copy_repairs


def _prepare_copy_conflicts(
    planned_by_dest_key: dict[str, dict[str, _Any]],
    destination_objects: dict[str, dict[str, _Any]],
    execution: _SortedMismatchExecutionContext,
) -> list[dict[str, _Any]]:
    """Back up size-conflicting ordinary destinations and return their repair plans."""

    copy_repairs: list[dict[str, _Any]] = []
    for destination_key, item in planned_by_dest_key.items():
        existing = destination_objects.get(destination_key)
        if existing is None or _same_size(item["source"], existing):
            continue
        backup_key = f"{execution.backup_prefix}/size-conflict/{destination_key}"
        execution.report["backups"].append(
            {
                "action": "backup_size_conflict_destination",
                "key": destination_key,
                "backup_key": backup_key,
                "status": "dry_run",
            }
        )
        if execution.execute:
            _s3_transport.copy_object(
                destination_key,
                backup_key,
                root=execution.root,
                runtime=execution.runtime,
            )
            _s3_verification.verify_key_matches(
                existing,
                backup_key,
                execution.root,
                execution.runtime,
            )
            execution.report["backups"][-1]["status"] = "backed_up"
        copy_repairs.append(item)
    return copy_repairs


def _prepare_generated_object_conflicts(
    generated_objects: list[dict[str, str]],
    destination_objects: dict[str, dict[str, _Any]],
    execution: _SortedMismatchExecutionContext,
) -> None:
    """Back up any pre-existing key before writing a reserved lineage marker."""

    for item in generated_objects:
        destination_key = item["destination_key"]
        existing = destination_objects.get(destination_key)
        if existing is None:
            continue
        backup_key = f"{execution.backup_prefix}/generated-marker-conflict/{destination_key}"
        execution.report["backups"].append(
            {
                "action": "backup_generated_marker_destination",
                "key": destination_key,
                "backup_key": backup_key,
                "status": "dry_run",
            }
        )
        if execution.execute:
            _s3_transport.copy_object(
                destination_key,
                backup_key,
                root=execution.root,
                runtime=execution.runtime,
            )
            _s3_verification.verify_key_matches(
                existing,
                backup_key,
                execution.root,
                execution.runtime,
            )
            execution.report["backups"][-1]["status"] = "backed_up"


__all__ = ["prepare_destination_conflicts"]
