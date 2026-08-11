"""Execute approved sorted-media mismatch plans with guarded S3 mutations.

The report coordinator supplies a complete correction plan and mutable evidence envelope.
This owner backs up conflicts, synchronizes and verifies destinations, writes lineage markers,
and deletes source objects only after every destination is ready.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from map.ingestion import sorted_mismatch_s3_transport as s3_transport
from map.ingestion import sorted_mismatch_s3_verification as s3_verification
from map.ingestion.sorted_mismatch_contracts import (
    SortedMismatchCorrectionPlan,
    SortedMismatchS3Root,
    same_size as _same_size,
)


@dataclass(frozen=True)
class SortedMismatchExecution:
    """Hold the S3 runtime and mutable evidence for one correction plan.

    Attributes:
        root: Bucket and prefix containing sorted-media objects.
        runtime: AWS CLI executable and endpoint settings.
        backup_prefix: S3 prefix for overwritten destination backups.
        execute: Whether mutations should run or remain a dry run.
        report: Mutable report envelope receiving operation evidence.
    """

    root: SortedMismatchS3Root
    runtime: s3_transport.SortedMismatchRuntime
    backup_prefix: str
    execute: bool
    report: dict[str, Any]


def apply_sorted_mismatch_plan(
    execution: SortedMismatchExecution,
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

    destination_objects = s3_verification.destination_objects(
        plan.destination_prefixes,
        execution.root,
        execution.runtime,
    )
    copy_repairs = _prepare_destination_conflicts(
        plan.planned_by_dest_key,
        destination_objects,
        execution,
    )
    _prepare_generated_object_conflicts(
        plan.generated_objects,
        destination_objects,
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
    execution: SortedMismatchExecution,
) -> None:
    """Record each prefix sync and execute it when mutation is enabled."""

    for source in plan.source_prefixes:
        if source.get("operation") != "prefix_sync":
            continue
        source_uri = f"s3://{execution.root.bucket}/{source['source_prefix']}"
        destination_uri = f"s3://{execution.root.bucket}/{source['destination_prefix']}"
        execution.report["syncs"].append(
            {
                "source_uri": source_uri,
                "destination_uri": destination_uri,
                "status": "dry_run",
            }
        )
        if execution.execute:
            s3_transport.sync_prefix(source_uri, destination_uri, execution.runtime)
            execution.report["syncs"][-1]["status"] = "synced"


def _copy_and_verify(
    items: list[dict[str, Any]],
    execution: SortedMismatchExecution,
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
    execution: SortedMismatchExecution,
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
    execution: SortedMismatchExecution,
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


def _prepare_destination_conflicts(
    planned_by_dest_key: dict[str, dict[str, Any]],
    destination_objects: dict[str, dict[str, Any]],
    execution: SortedMismatchExecution,
) -> list[dict[str, Any]]:
    """Back up size-conflicting destinations and return their repair plans."""

    copy_repairs: list[dict[str, Any]] = []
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
            s3_transport.copy_object(
                destination_key,
                backup_key,
                root=execution.root,
                runtime=execution.runtime,
            )
            s3_verification.verify_key_matches(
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
    destination_objects: dict[str, dict[str, Any]],
    execution: SortedMismatchExecution,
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
            s3_transport.copy_object(
                destination_key,
                backup_key,
                root=execution.root,
                runtime=execution.runtime,
            )
            s3_verification.verify_key_matches(
                existing,
                backup_key,
                execution.root,
                execution.runtime,
            )
            execution.report["backups"][-1]["status"] = "backed_up"


__all__ = ["SortedMismatchExecution", "apply_sorted_mismatch_plan"]
