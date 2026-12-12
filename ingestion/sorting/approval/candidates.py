"""Build and select sorting-approval candidates and their inert copy plans."""

from __future__ import annotations

from ingestion.spatial.spatial_boundary_labels import route_boundary_metadata, block_alias

from typing import Any, Iterable, Mapping, Sequence

from ingestion.media.report_set_duplicates import (
    duplicate_copy_tags,
    duplicate_set_contexts,
)
from ingestion.contracts.report_sets import (
    report_relative_set_path,
    report_set_id,
    report_set_identity,
    report_sorted_copy_suffix,
)
from ingestion.contracts.sorting_candidates import (
    is_ready_sorting_candidate,
    sorting_candidate,
    sorting_candidate_reasons,
    sorting_candidate_status,
)
from storage.s3.s3_uri import s3_uri as _s3_uri


def build_approval_candidates(
    report: Mapping[str, Any],
    *,
    source_bucket: str,
    report_uri: str | None,
    approved_set_ids: Iterable[str],
    approved_by: str | None,
    generated_at: str,
) -> list[dict[str, Any]]:
    """Build inert copy plans for every ready sorting set in a report.

    Args:
        report: Intake or organization report containing set records.
        source_bucket: Default bucket for sets that omit their own bucket.
        report_uri: Optional source-report identity recorded on each candidate.
        approved_set_ids: Set IDs explicitly authorized by an operator.
        approved_by: Operator identity recorded on approved candidates.
        generated_at: Stable approval timestamp recorded on approved candidates.

    Returns:
        Ready-set candidates in report order with approval, metadata, copy, and
        generated-object plans.
    """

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


def approved_candidates(
    candidates: Iterable[Mapping[str, Any]],
) -> list[Mapping[str, Any]]:
    """Select explicitly approved candidates in manifest order.

    Args:
        candidates: Approval-candidate mappings containing nested approval status.

    Returns:
        Candidates whose ``approval.status`` is ``approved``, preserving input order.
    """

    return [
        candidate
        for candidate in candidates
        if (candidate.get("approval") or {}).get("status") == "approved"
    ]


def build_skipped_sets(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Describe non-ready sorting sets skipped by the approval manifest.

    Args:
        report: Intake or organization report containing set records.

    Returns:
        Stable set identities, statuses, and reasons in report order.
    """

    return [
        {
            **report_set_identity(item),
            "sorting_status": sorting_candidate_status(item),
            "reasons": sorting_candidate_reasons(item),
        }
        for item in report.get("sets", [])
        if not is_ready_sorting_candidate(item)
    ]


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
    """Build one ready set's approval metadata and destination plans.

    Args:
        item: Ready report-set record.
        source_bucket: Default bucket when ``item`` omits one.
        report_uri: Optional source-report identity.
        approved_set_ids: Set IDs explicitly authorized by an operator.
        approved_by: Operator identity recorded for an approved set.
        generated_at: Approval timestamp recorded for an approved set.
        duplicate_context: Optional duplicate-set metadata for this occurrence.

    Returns:
        Complete approval candidate with copy and generated-object plans.
    """

    set_id = report_set_id(item)
    candidate = sorting_candidate(item)
    destination_prefix = str(candidate.get("destination_prefix") or "")
    bucket = source_bucket or str(item.get("bucket") or "")
    status = "approved" if set_id in approved_set_ids else "pending"
    lineage_tags = _lineage_copy_tags(item)
    block_metadata = (
        {"block_alias": block_alias(str(candidate["block_id"]))}
        if candidate.get("block_id")
        else {}
    )
    route_metadata = (
        route_boundary_metadata(str(candidate["route_boundary_id"]))
        if candidate.get("route_boundary_id")
        else {}
    )
    lineage_tags.update(
        {
            "ihv:" + key.replace("_", "-"): value
            for key, value in (route_metadata | block_metadata).items()
        }
    )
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
            **route_metadata,
            **block_metadata,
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
    """Build one inert destination-copy plan for every file in a ready set.

    Args:
        bucket: Destination S3 bucket.
        relative_set_path: Report-relative source-set path.
        destination_prefix: Approved sorted destination prefix.
        files: Source object records in report order.
        duplicate_context: Optional duplicate-set metadata for copy tags.
        lineage_tags: Optional split-lineage tags shared by every source object.

    Returns:
        Copy plans with guarded source identity and destination tags.
    """

    return [
        {
            "source_uri": str(item.get("uri") or ""),
            "source_key": str(item.get("key") or ""),
            "source_etag": item.get("etag"),
            "destination_uri": _s3_uri(bucket, destination_key),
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
    """Build validated destination-bound plaintext lineage-marker plans.

    Args:
        item: Report-set record containing optional lineage-marker files.
        destination_prefix: Approved sorted destination prefix.

    Returns:
        Valid marker plans in source order; malformed entries are omitted.
    """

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
    """Build copy tags that distinguish intentional split media.

    Args:
        item: Report-set record containing optional split-lineage fields.

    Returns:
        Split tags, or an empty mapping for an ordinary unsplit set.
    """

    source_set_id = str(item.get("split_from_set_id") or "")
    if not source_set_id:
        return {}
    return {
        "ihv:lineage-relation": "split",
        "ihv:split-from-set-id": source_set_id,
        "ihv:split-block-id": str(item.get("split_block_id") or ""),
    }


def _duplicate_metadata(duplicate_context: Mapping[str, Any] | None) -> dict[str, Any]:
    """Project duplicate-set context into candidate metadata.

    Args:
        duplicate_context: Duplicate facts for this set occurrence, when applicable.

    Returns:
        Approval metadata fields, or an empty mapping for a unique set ID.
    """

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


__all__ = ["approved_candidates", "build_approval_candidates", "build_skipped_sets"]
