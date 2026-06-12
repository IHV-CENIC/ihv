"""Approval and rollback manifests for unsorted-media sorting candidates."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


def build_sorting_approval_plan(
    report: Mapping[str, Any],
    *,
    report_uri: str | None = None,
    approved_set_ids: Iterable[str] = (),
    approved_by: str | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build a reviewable approval manifest from an unsorted-intake report.

    The manifest is intentionally inert. It records exact source and destination objects,
    but does not imply approval unless a set ID is explicitly listed in ``approved_set_ids``.
    """

    approved_ids = set(approved_set_ids)
    timestamp = generated_at or datetime.now(UTC).replace(microsecond=0).isoformat()
    source = dict(report.get("source") or {})
    source_bucket = str(source.get("bucket") or "")
    ready_sets = [
        item
        for item in report.get("sets", [])
        if (item.get("sorting_candidate") or {}).get("status") == "ready"
    ]
    candidates = [
        _candidate_entry(
            item,
            source_bucket=source_bucket,
            report_uri=report_uri,
            approved_set_ids=approved_ids,
            approved_by=approved_by,
            generated_at=timestamp,
        )
        for item in ready_sets
    ]
    approved_candidates = [
        item for item in candidates if item["approval"]["status"] == "approved"
    ]
    skipped = [
        {
            "set_id": str(item.get("set_id") or ""),
            "relative_set_path": str(item.get("relative_set_path") or ""),
            "sorting_status": str((item.get("sorting_candidate") or {}).get("status") or ""),
            "reasons": list((item.get("sorting_candidate") or {}).get("reasons") or []),
        }
        for item in report.get("sets", [])
        if (item.get("sorting_candidate") or {}).get("status") != "ready"
    ]
    return {
        "schema_version": 1,
        "generated_at": timestamp,
        "source_report": report_uri,
        "source": source,
        "safety": {
            "copy_is_source_retaining": True,
            "copy_step_requires_approved_status": True,
            "delete_source_objects": False,
            "rollback_deletes_destination_copies_only": True,
        },
        "summary": {
            "ready_candidate_count": len(candidates),
            "approved_candidate_count": len(approved_candidates),
            "pending_candidate_count": len(candidates) - len(approved_candidates),
            "skipped_set_count": len(skipped),
            "approved_object_count": sum(
                len(item["copy_operations"]) for item in approved_candidates
            ),
        },
        "approval_candidates": candidates,
        "skipped_sets": skipped,
    }


def build_sorting_rollback_plan(
    approval_plan: Mapping[str, Any],
    *,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build a rollback manifest for approved copy/tagging operations."""

    timestamp = generated_at or datetime.now(UTC).replace(microsecond=0).isoformat()
    approved = [
        item
        for item in approval_plan.get("approval_candidates", [])
        if (item.get("approval") or {}).get("status") == "approved"
    ]
    operations = [
        _rollback_operation(candidate, operation)
        for candidate in approved
        for operation in candidate.get("copy_operations", [])
    ]
    return {
        "schema_version": 1,
        "generated_at": timestamp,
        "source_approval_plan": approval_plan.get("source_report"),
        "safety": {
            "delete_source_objects": False,
            "delete_destination_copies": True,
            "verify_source_objects_before_rollback": True,
        },
        "summary": {
            "approved_candidate_count": len(approved),
            "rollback_operation_count": len(operations),
        },
        "rollback_operations": operations,
    }


def write_sorting_approval_workflow(
    report_path: str | Path,
    approval_output_path: str | Path,
    rollback_output_path: str | Path,
    *,
    approved_set_ids: Iterable[str] = (),
    approved_by: str | None = None,
) -> dict[str, Any]:
    """Read an intake report and write approval plus rollback JSON manifests."""

    report_file = Path(report_path)
    report = json.loads(report_file.read_text(encoding="utf-8"))
    approval = build_sorting_approval_plan(
        report,
        report_uri=str(report_file),
        approved_set_ids=approved_set_ids,
        approved_by=approved_by,
    )
    rollback = build_sorting_rollback_plan(approval)
    approval_file = Path(approval_output_path)
    rollback_file = Path(rollback_output_path)
    approval_file.parent.mkdir(parents=True, exist_ok=True)
    rollback_file.parent.mkdir(parents=True, exist_ok=True)
    approval_file.write_text(
        json.dumps(approval, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    rollback_file.write_text(
        json.dumps(rollback, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return {
        "approval_output": str(approval_file),
        "rollback_output": str(rollback_file),
        "summary": approval["summary"],
        "rollback_summary": rollback["summary"],
    }


def _candidate_entry(
    item: Mapping[str, Any],
    *,
    source_bucket: str,
    report_uri: str | None,
    approved_set_ids: set[str],
    approved_by: str | None,
    generated_at: str,
) -> dict[str, Any]:
    set_id = str(item.get("set_id") or "")
    candidate = item.get("sorting_candidate") or {}
    destination_prefix = str(candidate.get("destination_prefix") or "")
    bucket = source_bucket or str(item.get("bucket") or "")
    status = "approved" if set_id in approved_set_ids else "pending"
    return {
        "set_id": set_id,
        "relative_set_path": str(item.get("relative_set_path") or ""),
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
        },
        "preflight_checks": [
            "sorting_candidate.status must be ready",
            "approval.status must be approved",
            "source object key and ETag must match the source report",
            "destination object must not already exist unless overwrite is explicitly enabled",
            "copy operation must keep the original unsorted source object",
        ],
        "copy_operations": _copy_operations(
            bucket,
            str(item.get("relative_set_path") or ""),
            destination_prefix,
            item.get("files", []),
        ),
    }


def _copy_operations(
    bucket: str,
    relative_set_path: str,
    destination_prefix: str,
    files: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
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
            },
        }
        for item in files
        for destination_key in [
            f"{destination_prefix}{_destination_suffix(relative_set_path, item)}"
        ]
    ]


def _destination_suffix(relative_set_path: str, item: Mapping[str, Any]) -> str:
    relative_path = str(item.get("relative_path") or item.get("file_name") or "")
    set_path = relative_set_path.strip("/")
    if set_path and relative_path == set_path:
        return Path(relative_path).name
    prefix = f"{set_path}/" if set_path else ""
    if prefix and relative_path.startswith(prefix):
        return relative_path[len(prefix) :]
    return Path(relative_path).name


def _rollback_operation(
    candidate: Mapping[str, Any],
    operation: Mapping[str, Any],
) -> dict[str, Any]:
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
