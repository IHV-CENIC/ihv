"""Payload builders for Dagster cluster-smoke map-ingestion runs."""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion import dagster_outputs as _dagster_outputs
from map.ingestion import review_action_requests as _review_action_requests


def cluster_smoke_review_request(
    defaults: Mapping[str, Any],
    ready_set_ids: Sequence[str],
) -> _review_action_requests.ReviewActionWorkflowRequest:
    """Build the review-action request used by cluster-smoke runs.

    Args:
        defaults: Cluster-smoke defaults containing report and artifact paths.
        ready_set_ids: Ready unsorted set IDs to approve for dry-run copy
            planning.

    Returns:
        Review-action workflow request configured for non-destructive copy and
        tagging validation.
    """

    return _review_action_requests.ReviewActionWorkflowRequest(
        str(defaults["unsorted_intake_output_path"]),
        str(defaults["approval_output_path"]),
        str(defaults["rollback_output_path"]),
        str(defaults["copy_report_output_path"]),
        rollback_report_output_path=str(defaults["rollback_report_output_path"]),
        approve_set_ids=list(ready_set_ids),
        reviewed_by="cluster-smoke",
        trigger_copy_tagging=True,
        execute_copy_tagging=False,
        max_copy_operations=int(defaults["max_copy_operations"]),
        endpoint_url=os.environ.get("S3_ENDPOINT_URL") or None,
        aws_cli=os.environ.get("MAP_AWS_CLI") or None,
    )


def cluster_smoke_payload(
    defaults: Mapping[str, Any],
    *,
    ready_set_ids: Sequence[str],
    review_actions: Mapping[str, Any],
    review_table: Mapping[str, Any],
    sorted_registration: Mapping[str, Any],
) -> dict[str, Any]:
    """Return the JSON payload emitted by the cluster-smoke summary asset.

    Args:
        defaults: Cluster-smoke defaults containing source and output paths.
        ready_set_ids: Ready unsorted set IDs approved during the smoke run.
        review_actions: Output from the review-action workflow.
        review_table: File-backed review-table summary payload.
        sorted_registration: File-backed sorted-registration summary payload.

    Returns:
        JSON-serializable summary and path payload for Dagster metadata.

    Raises:
        OSError: If the unsorted-intake report cannot be read.
        json.JSONDecodeError: If the unsorted-intake report is malformed.
    """

    approved_set_ids = list(ready_set_ids)
    summary = {
        "unsorted_intake": _dagster_outputs.json_report_output(
            str(defaults["unsorted_intake_output_path"])
        ).get("summary", {}),
        "unsorted_review_table": review_table.get("summary", {}),
        "sorted_registration": {
            "store_root": sorted_registration.get("store_root"),
            "registered_count": sorted_registration.get("registered_count", 0),
            "review_needed_count": sorted_registration.get("review_needed_count", 0),
        },
        "review_actions": review_actions["summary"],
        "copy_report": review_actions["copy_report_summary"],
        "approved_set_ids": approved_set_ids,
    }
    return {
        "summary": summary,
        "paths": {
            "unsorted_report_path": str(defaults["unsorted_intake_output_path"]),
            "review_table_path": str(review_table.get("json_path") or ""),
            "copy_report_path": review_actions["copy_report_output"],
            "sorted_catalog_root": str(defaults["sorted_validation_store_root"]),
        },
    }


def cluster_smoke_preview(summary: Mapping[str, Any]) -> str:
    """Render a compact Markdown preview for the cluster-smoke validation job.

    Args:
        summary: Cluster-smoke summary payload containing optional approved-set,
            sorted-registration, review-action, and copy-report counts.

    Returns:
        Markdown text suitable for Dagster materialization preview metadata.
    """

    registration = dict(summary.get("sorted_registration") or {})
    review_actions = dict(summary.get("review_actions") or {})
    copy_report = dict(summary.get("copy_report") or {})
    return "\n".join(
        [
            "# Map ingestion cluster smoke",
            "",
            f"Approved smoke sets: {len(summary.get('approved_set_ids') or [])}",
            f"Registered sorted sets: {registration.get('registered_count', 0)}",
            f"Review-needed sorted sets: {registration.get('review_needed_count', 0)}",
            f"Ready candidates: {review_actions.get('ready_candidate_count', 0)}",
            f"Dry-run copy operations: {copy_report.get('dry_run_operation_count', 0)}",
            f"Failed copy operations: {copy_report.get('failed_operation_count', 0)}",
        ]
    )


__all__ = [
    "cluster_smoke_payload",
    "cluster_smoke_preview",
    "cluster_smoke_review_request",
]
