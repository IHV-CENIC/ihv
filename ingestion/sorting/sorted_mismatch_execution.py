"""Execute approved sorted-media mismatch plans with guarded S3 mutations.

The report coordinator supplies a complete correction plan and direct execution context.
Destination preflight backs up conflicts first; this owner then synchronizes and verifies
destinations, writes lineage markers, and deletes sources only after every destination is
ready.
"""

from __future__ import annotations

from typing import Any

from ingestion.sorting import sorted_mismatch_destination_preflight as _destination_preflight
from ingestion.sorting import sorted_mismatch_s3_transport as s3_transport
from ingestion.sorting import sorted_mismatch_s3_verification as s3_verification
from ingestion.sorting.sorted_mismatch_contracts import (
    SortedMismatchCorrectionPlan,
)
from ingestion.sorting.sorted_mismatch_execution_context import (
    SortedMismatchExecutionContext as _SortedMismatchExecutionContext,
)
from ingestion.sorting.sorted_mismatch_plan_duplicate import (
    verify_duplicate_cleanup_plans as _verify_duplicate_cleanup_plans,
)
from storage.s3.s3_uri import s3_uri as _s3_uri


def apply_sorted_mismatch_plan(
    execution: _SortedMismatchExecutionContext,
    plan: SortedMismatchCorrectionPlan,
) -> dict[str, int]:
    """Apply one correction plan and return remaining object counts by source set.

    Args:
        execution: S3 runtime, mutation mode, backup prefix, and report evidence.
        plan: Complete approved object-copy, generated-marker, and deletion plan.

    Returns:
        Remaining object count keyed by source set path.

    Raises:
        RuntimeError: If destination verification or source cleanup is incomplete.
    """

    duplicate_cleanup_count = sum(
        item.get("operation") == "verified_duplicate_retirement"
        for item in plan.source_prefixes
    )
    if (
        execution.execute
        and duplicate_cleanup_count
        and s3_transport.bucket_versioning_status(execution.root, execution.runtime)
        != "Enabled"
    ):
        raise RuntimeError("duplicate cleanup requires S3 bucket versioning to be Enabled")

    copy_repairs = _destination_preflight.prepare_destination_conflicts(
        plan,
        execution,
    )
    _sync_prefixes(plan, execution)
    if not execution.execute:
        return {item["source"]: int(item["object_count"]) for item in plan.source_prefixes}

    copy_repairs.extend(
        s3_verification.mismatched_after_sync(
            plan.planned_by_dest_key,
            plan.destination_prefixes,
            root=execution.root,
            runtime=execution.runtime,
        )
    )
    _copy_and_verify(
        _unique_copy_items([*copy_repairs, *plan.copy_operations]),
        execution,
    )
    s3_verification.verify_all_destinations(
        plan.planned_by_dest_key,
        plan.destination_prefixes,
        root=execution.root,
        runtime=execution.runtime,
    )
    _verify_duplicate_cleanup_plans(
        plan.source_prefixes,
        root=execution.root,
        list_objects=lambda prefix, root: s3_transport.list_objects(
            prefix,
            root,
            execution.runtime,
        ),
    )
    _mark_verified_duplicate_syncs(execution.report)
    _write_generated_objects(plan, execution)
    deleted_sources = s3_transport.delete_keys(
        list(plan.source_delete_keys),
        root=execution.root,
        runtime=execution.runtime,
    )
    execution.report["deletions"].append(
        {"action": "delete_source_objects", "count": deleted_sources}
    )
    return _remaining_sources_after_delete(plan, execution)


def _sync_prefixes(
    plan: SortedMismatchCorrectionPlan,
    execution: _SortedMismatchExecutionContext,
) -> None:
    """Record each prefix sync and execute it when mutation is enabled."""

    for source in plan.source_prefixes:
        operation = source.get("operation")
        if operation not in {"prefix_sync", "verified_duplicate_retirement"}:
            continue
        source_uri = _s3_uri(execution.root.bucket, source["source_prefix"])
        destination_uri = _s3_uri(execution.root.bucket, source["destination_prefix"])
        execution.report["syncs"].append(
            {
                "source_uri": source_uri,
                "destination_uri": destination_uri,
                "status": "dry_run",
                "operation": operation,
            }
        )
        if execution.execute and operation == "prefix_sync":
            s3_transport.sync_prefix(source_uri, destination_uri, execution.runtime)
            execution.report["syncs"][-1]["status"] = "synced"
        elif execution.execute:
            execution.report["syncs"][-1]["status"] = "pending_verification"


def _mark_verified_duplicate_syncs(report: dict[str, Any]) -> None:
    """Mark retained-prefix mappings usable by backup reconciliation."""

    for item in report.get("syncs", []):
        if (
            item.get("operation") == "verified_duplicate_retirement"
            and item.get("status") == "pending_verification"
        ):
            item["status"] = "synced"


def _copy_and_verify(
    items: list[dict[str, Any]],
    execution: _SortedMismatchExecutionContext,
) -> None:
    """Copy unique repair items and verify every resulting destination key."""

    for item in items:
        if item["source_key"] != item["destination_key"]:
            s3_transport.copy_object(
                item["source_key"],
                item["destination_key"],
                root=execution.root,
                runtime=execution.runtime,
            )
        s3_verification.verify_key_matches(
            item["source"],
            item["destination_key"],
            execution.root,
            execution.runtime,
        )
        execution.report["copies"].append(
            {
                "source_key": item["source_key"],
                "destination_key": item["destination_key"],
            }
        )


def _write_generated_objects(
    plan: SortedMismatchCorrectionPlan,
    execution: _SortedMismatchExecutionContext,
) -> None:
    """Write and verify every planned lineage-marker object."""

    for item in plan.generated_objects:
        s3_transport.put_text_object(
            item["destination_key"],
            item["content"],
            content_type=item["content_type"],
            root=execution.root,
            runtime=execution.runtime,
        )
        s3_verification.verify_text_object(
            item["destination_key"],
            item["content"],
            root=execution.root,
            runtime=execution.runtime,
        )
        execution.report["generated_objects"].append(
            {
                "destination_key": item["destination_key"],
                "relation_type": item["relation_type"],
                "status": "written",
            }
        )


def _remaining_sources_after_delete(
    plan: SortedMismatchCorrectionPlan,
    execution: _SortedMismatchExecutionContext,
) -> dict[str, int]:
    """Return remaining counts after rejecting unexpected undeleted source keys."""

    kept_source_keys = set(plan.kept_source_keys)
    remaining_sources: dict[str, int] = {}
    unexpected_remaining: dict[str, list[str]] = {}
    for item in plan.source_prefixes:
        remaining = s3_transport.list_objects(
            item["source_prefix"],
            execution.root,
            execution.runtime,
        )
        remaining_sources[item["source"]] = len(remaining)
        unexpected = [
            str(source.get("Key") or "")
            for source in remaining
            if str(source.get("Key") or "") not in kept_source_keys
        ]
        if unexpected:
            unexpected_remaining[item["source"]] = unexpected
    if unexpected_remaining:
        raise RuntimeError(
            "source objects remain after delete: "
            f"{ {key: len(value) for key, value in unexpected_remaining.items()} }"
        )
    return remaining_sources


def _unique_copy_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return the last planned copy item for each non-empty destination key."""

    unique: dict[str, dict[str, Any]] = {}
    for item in items:
        key = str(item.get("destination_key") or "")
        if key:
            unique[key] = item
    return list(unique.values())


__all__ = ["apply_sorted_mismatch_plan"]
