"""Payload builders for sorting approval copy and rollback operations."""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Sequence

from map.ingestion.report_set_duplicates import (
    duplicate_copy_tags,
    duplicate_set_contexts,
)
from map.ingestion.report_sets import (
    report_relative_set_path,
    report_set_id,
    report_set_identity,
    report_sorted_copy_suffix,
)
from map.ingestion.sorting_candidates import (
    is_ready_sorting_candidate,
    sorting_candidate,
    sorting_candidate_reasons,
    sorting_candidate_status,
)


def build_approval_candidates(
    report: Mapping[str, Any],
    *,
    source_bucket: str,
    report_uri: str | None,
    approved_set_ids: Iterable[str],
    approved_by: str | None,
    generated_at: str,
) -> list[dict[str, Any]]:
    """Return approval candidates for every ready sorting set in a report."""

    approved_ids = set(approved_set_ids)
    sets = list(report.get("sets", []))
    duplicate_context_by_index = duplicate_set_contexts(sets)
    candidates = []
    for index, item in enumerate(sets):
        if not is_ready_sorting_candidate(item):
            continue
        candidates.append(
            _candidate_entry(
                item,
                source_bucket=source_bucket,
                report_uri=report_uri,
                approved_set_ids=approved_ids,
                approved_by=approved_by,
                generated_at=generated_at,
                duplicate_context=duplicate_context_by_index.get(index),
            )
        )
    return candidates


def build_skipped_sets(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return non-ready sorting sets skipped by the approval manifest."""

    return [
        {
            **report_set_identity(item),
            "sorting_status": sorting_candidate_status(item),
            "reasons": sorting_candidate_reasons(item),
        }
        for item in report.get("sets", [])
        if not is_ready_sorting_candidate(item)
    ]


def approved_candidates(approval_plan: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Return approved candidates from an approval manifest."""

    return [
        item
        for item in approval_plan.get("approval_candidates", [])
        if (item.get("approval") or {}).get("status") == "approved"
    ]


def build_rollback_operations(
    candidates: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Return rollback operations for approved copy/tagging candidates."""

    copy_rollbacks = [
        _rollback_operation(candidate, operation)
        for candidate in candidates
        for operation in candidate.get("copy_operations", [])
    ]
    marker_rollbacks = [
        _generated_marker_rollback_operation(candidate, marker)
        for candidate in candidates
        for marker in candidate.get("generated_objects", [])
    ]
    return [*copy_rollbacks, *marker_rollbacks]


def _candidate_entry(
    item: Mapping[str, Any],
    *,
    source_bucket: str,
    report_uri: str | None,
    approved_set_ids: set[str],
    approved_by: str | None,
    generated_at: str,
    duplicate_context: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Return one approval candidate entry for a ready sorting candidate."""

    set_id = report_set_id(item)
    candidate = sorting_candidate(item)
    destination_prefix = str(candidate.get("destination_prefix") or "")
    bucket = source_bucket or str(item.get("bucket") or "")
    status = "approved" if set_id in approved_set_ids else "pending"
    lineage_tags = _lineage_copy_tags(item)
    return {
        "set_id": set_id,
        "relative_set_path": report_relative_set_path(item),
        "source_report": report_uri,
        "sorting_status": str(candidate.get("status") or ""),
        "approval": {
            "status": status,
            "approved_by": approved_by if status == "approved" else None,
            "approved_at": generated_at if status == "approved" else None,
        },
        "destination": {
            "bucket": bucket,
            "prefix": destination_prefix,
            "uri": str(candidate.get("destination_uri") or ""),
        },
        "metadata": {
            "block_id": candidate.get("block_id"),
            "capture_date": candidate.get("capture_date"),
            "source": candidate.get("source"),
            "set_name": candidate.get("set_name"),
            "object_count": item.get("object_count"),
            "total_size": item.get("total_size"),
            **_duplicate_metadata(duplicate_context),
        },
        "preflight_checks": [
            "sorting_candidate.status must be ready",
            "approval.status must be approved",
            "source object key and ETag must match the source report",
            "destination object must not already exist unless overwrite is explicitly enabled",
            "source object is deleted only after every selected destination copy is verified",
        ],
        "copy_operations": _copy_operations(
            bucket,
            report_relative_set_path(item),
            destination_prefix,
            item.get("files", []),
            duplicate_context,
            lineage_tags,
        ),
        "generated_objects": _generated_lineage_objects(item, destination_prefix),
    }


def _copy_operations(
    bucket: str,
    relative_set_path: str,
    destination_prefix: str,
    files: Sequence[Mapping[str, Any]],
    duplicate_context: Mapping[str, Any] | None,
    lineage_tags: Mapping[str, str],
) -> list[dict[str, Any]]:
    """Build copy operations for every file in a ready set."""

    return [
        {
            "source_uri": str(item.get("uri") or ""),
            "source_key": str(item.get("key") or ""),
            "source_etag": item.get("etag"),
            "destination_uri": f"s3://{bucket}/{destination_key}",
            "destination_key": destination_key,
            "size": item.get("size"),
            "copy_tags": {
                "ihv:sorting-status": "approved",
                "ihv:source-key": str(item.get("key") or ""),
                **duplicate_copy_tags(duplicate_context),
                **lineage_tags,
            },
        }
        for item in files
        for destination_key in [
            f"{destination_prefix}{report_sorted_copy_suffix(relative_set_path, item)}"
        ]
    ]


def _generated_lineage_objects(
    item: Mapping[str, Any],
    destination_prefix: str,
) -> list[dict[str, Any]]:
    """Return destination-bound plaintext lineage marker plans."""

    generated = []
    for marker in item.get("lineage_marker_files") or []:
        if not isinstance(marker, Mapping):
            continue
        file_name = str(marker.get("file_name") or "").strip("/")
        content = str(marker.get("content") or "")
        if not file_name or "/" in file_name or not content:
            continue
        generated.append(
            {
                "content": content,
                "content_type": "text/plain; charset=utf-8",
                "destination_key": f"{destination_prefix}{file_name}",
                "file_name": file_name,
                "relation_type": str(marker.get("relation_type") or "split"),
            }
        )
    return generated


def _lineage_copy_tags(item: Mapping[str, Any]) -> dict[str, str]:
    """Return object tags that distinguish intentional split media copies."""

    source_set_id = str(item.get("split_from_set_id") or "")
    if not source_set_id:
        return {}
    return {
        "ihv:lineage-relation": "split",
        "ihv:split-from-set-id": source_set_id,
        "ihv:split-block-id": str(item.get("split_block_id") or ""),
    }


def _duplicate_metadata(duplicate_context: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return duplicate-set metadata for approval candidates."""

    if not duplicate_context:
        return {}
    return {
        "duplicate_set_count": duplicate_context.get("duplicate_set_count"),
        "duplicate_set_index": duplicate_context.get("duplicate_set_index"),
        "duplicate_set_same_block": duplicate_context.get("duplicate_set_same_block"),
        "duplicate_set_block_id": duplicate_context.get("duplicate_set_block_id"),
        "duplicate_classification": duplicate_context.get("duplicate_classification"),
        "duplicate_set_paths": list(duplicate_context.get("duplicate_set_paths") or []),
    }


def _rollback_operation(
    candidate: Mapping[str, Any],
    operation: Mapping[str, Any],
) -> dict[str, Any]:
    """Return one destination-copy rollback operation."""

    return {
        "set_id": candidate.get("set_id"),
        "action": "delete_destination_copy",
        "destination_uri": operation.get("destination_uri"),
        "destination_key": operation.get("destination_key"),
        "source_uri": operation.get("source_uri"),
        "source_key": operation.get("source_key"),
        "source_etag": operation.get("source_etag"),
        "preflight_checks": [
            "source object still exists with the recorded ETag",
            "destination object matches the approved copy destination",
        ],
    }


def _generated_marker_rollback_operation(
    candidate: Mapping[str, Any],
    marker: Mapping[str, Any],
) -> dict[str, Any]:
    """Return a guarded rollback operation for one generated lineage marker."""

    first_copy = next(iter(candidate.get("copy_operations") or []), {})
    bucket = str((candidate.get("destination") or {}).get("bucket") or "")
    destination_key = str(marker.get("destination_key") or "")
    return {
        "set_id": candidate.get("set_id"),
        "action": "delete_generated_lineage_marker",
        "destination_uri": f"s3://{bucket}/{destination_key}",
        "destination_key": destination_key,
        "source_uri": first_copy.get("source_uri"),
        "source_key": first_copy.get("source_key"),
        "source_etag": first_copy.get("source_etag"),
        "preflight_checks": [
            "source object still exists with the recorded ETag",
            "generated lineage marker destination exists",
        ],
    }


__all__ = [
    "approved_candidates",
    "build_approval_candidates",
    "build_rollback_operations",
    "build_skipped_sets",
]
