"""Build Dagster cluster-smoke result payloads for map ingestion."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

import ingestion.contracts.report_sets as _report_sets
import ingestion.contracts.sorting_candidates as _sorting_candidates
import ingestion.dagster.reports.outputs as _dagster_outputs
import ingestion.dagster.standalone.cluster_smoke_payloads as _smoke_payloads
import ingestion.review.actions.workflow as _review_actions
from common.io.json_helpers import load_json_object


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
        ValueError: If a referenced JSON report is not an object.
    """

    ready_set_ids = ready_sorting_candidate_ids(
        str(defaults["unsorted_intake_output_path"]),
        int(defaults["approval_ready_set_limit"]),
    )
    review_actions = _review_actions.write_review_action_workflow(
        _smoke_payloads.cluster_smoke_review_request(defaults, ready_set_ids)
    )
    sorted_registration = _dagster_outputs.sorted_registration_output(
        str(defaults["sorted_validation_store_root"])
    )
    review_table = _dagster_outputs.review_table_output(
        str(defaults["unsorted_review_table_output_base"])
    )
    return _smoke_payloads.cluster_smoke_payload(
        defaults,
        ready_set_ids=ready_set_ids,
        review_actions=review_actions,
        review_table=review_table,
        sorted_registration=sorted_registration,
    )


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
        ValueError: If the report is not an object.
    """

    path = Path(report_path)
    if limit <= 0 or not path.exists():
        return []
    report = load_json_object(path)
    return [
        set_id
        for item in report.get("sets", [])
        for set_id in [_report_sets.report_set_id(item)]
        if set_id and _sorting_candidates.is_ready_sorting_candidate(item)
    ][:limit]


__all__ = [
    "cluster_smoke_result",
    "ready_sorting_candidate_ids",
]
