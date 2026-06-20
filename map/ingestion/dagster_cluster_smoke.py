"""Build Dagster cluster-smoke result payloads for map ingestion."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Mapping

from map.ingestion.report_sets import report_set_id
from map.ingestion.dagster_outputs import (
    json_report_output,
    review_table_output,
    sorted_registration_output,
)
from map.ingestion.review_actions import (
    ReviewActionWorkflowRequest,
    write_review_action_workflow,
)
from map.ingestion.sorting_candidates import is_ready_sorting_candidate


def cluster_smoke_result(defaults: Mapping[str, Any]) -> dict[str, Any]:
    """Run and summarize the bounded non-destructive cluster-smoke workflow.

    The smoke workflow selects ready sorting candidates from an intake report,
    writes review-action artifacts in dry-run mode, and summarizes existing
    sorted-registration and review-table outputs. It does not execute copy or
    tagging operations.

    Args:
        defaults: Cluster-smoke defaults containing report paths, output paths,
            approval limits, copy-operation limits, and the validation catalog
            root.

    Returns:
        JSON-serializable payload with ``summary`` counts and ``paths`` for
        generated or inspected artifacts.

    Raises:
        OSError: If required report or artifact files cannot be read or written.
        json.JSONDecodeError: If a referenced JSON report is malformed.
    """

    ready_set_ids = ready_sorting_candidate_ids(
        str(defaults["unsorted_intake_output_path"]),
        int(defaults["approval_ready_set_limit"]),
    )
    review_actions = write_review_action_workflow(
        ReviewActionWorkflowRequest(
            str(defaults["unsorted_intake_output_path"]),
            str(defaults["approval_output_path"]),
            str(defaults["rollback_output_path"]),
            str(defaults["copy_report_output_path"]),
            rollback_report_output_path=str(defaults["rollback_report_output_path"]),
            approve_set_ids=ready_set_ids,
            reviewed_by="cluster-smoke",
            trigger_copy_tagging=True,
            execute_copy_tagging=False,
            max_copy_operations=int(defaults["max_copy_operations"]),
            endpoint_url=os.environ.get("S3_ENDPOINT_URL") or None,
            aws_cli=os.environ.get("MAP_AWS_CLI") or None,
        )
    )
    sorted_registration = sorted_registration_output(
        str(defaults["sorted_validation_store_root"])
    )
    review_table = review_table_output(str(defaults["unsorted_review_table_output_base"]))
    summary = {
        "unsorted_intake": json_report_output(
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
        "approved_set_ids": ready_set_ids,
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


def ready_sorting_candidate_ids(report_path: str, limit: int) -> list[str]:
    """Return ready sorting-candidate set IDs from a generated intake report.

    Args:
        report_path: Path to an unsorted-intake JSON report.
        limit: Maximum number of ready set IDs to return. A non-positive value
            disables selection.

    Returns:
        Ready sorting-candidate set IDs in report order, capped by ``limit``.
        Missing reports or non-positive limits return an empty list.

    Raises:
        OSError: If the report exists but cannot be read.
        json.JSONDecodeError: If the report file is not valid JSON.
    """

    path = Path(report_path)
    if limit <= 0 or not path.exists():
        return []
    report = json.loads(path.read_text(encoding="utf-8"))
    return [
        set_id
        for item in report.get("sets", [])
        for set_id in [report_set_id(item)]
        if set_id and is_ready_sorting_candidate(item)
    ][:limit]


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
    "cluster_smoke_preview",
    "cluster_smoke_result",
    "ready_sorting_candidate_ids",
]
