"""Normalize review-decision inputs for sorting review-action workflows."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ingestion.review_action_requests import ReviewActionWorkflowRequest
from ingestion.review_decisions import (
    parse_block_overrides,
    parse_set_id_list,
)
from ingestion.review_sheet_decisions import parse_review_sheet


@dataclass(frozen=True)
class ReviewActionInputs:
    """Merged operator decisions consumed by review-action workflows.

    Attributes:
        approved_set_ids: Set IDs approved from the editable sheet and direct form input.
        rejected_set_ids: Set IDs rejected from the editable sheet and direct form input.
        ignored_set_ids: Set IDs excluded by editable sheet ``ignore`` actions.
        ignored_relative_set_paths: Exact relative set paths excluded by ``ignore`` actions.
        route_overrides: Reviewed set-id to UGCS route-id assignments.
        block_overrides: Reviewed set-id to block-id assignments.
        split_block_overrides: Reviewed set-id to split block IDs for mixed-block sets.
        review_notes: Reviewed set-id to operator note values.
        reviewed_by: Operator identity after direct request overrides sheet values.
        review_sheet_path: Review sheet path used for metadata output.
    """

    approved_set_ids: list[str]
    rejected_set_ids: list[str]
    ignored_set_ids: list[str]
    ignored_relative_set_paths: list[str]
    block_overrides: dict[str, str]
    split_block_overrides: dict[str, list[str]]
    review_notes: dict[str, str]
    reviewed_by: str | None
    review_sheet_path: str
    route_overrides: dict[str, str] = field(default_factory=dict)


def review_action_inputs_from_request(
    request: ReviewActionWorkflowRequest,
) -> ReviewActionInputs:
    """Return merged review decisions from a workflow request.

    Args:
        request: Review-action workflow request containing optional editable
            sheet and direct form inputs.

    Returns:
        Normalized review-action inputs ready for candidate amendment and
        approval planning.

    Raises:
        json.JSONDecodeError: If JSON block overrides cannot be parsed.
        OSError: If an existing review sheet cannot be opened or read.
        csv.Error: If the review sheet contains malformed CSV input.
    """

    sheet_actions = parse_review_sheet(request.review_sheet_path)
    return ReviewActionInputs(
        approved_set_ids=[
            *sheet_actions.approve_set_ids,
            *parse_set_id_list(request.approve_set_ids),
        ],
        rejected_set_ids=[
            *sheet_actions.reject_set_ids,
            *parse_set_id_list(request.reject_set_ids),
        ],
        ignored_set_ids=list(sheet_actions.ignored_set_ids),
        ignored_relative_set_paths=list(sheet_actions.ignored_relative_set_paths),
        route_overrides=parse_block_overrides(request.route_overrides),
        block_overrides={
            **sheet_actions.block_overrides,
            **parse_block_overrides(request.block_overrides),
        },
        split_block_overrides=dict(sheet_actions.split_block_overrides),
        review_notes=dict(sheet_actions.review_notes),
        reviewed_by=request.reviewed_by or sheet_actions.reviewed_by or None,
        review_sheet_path=str(request.review_sheet_path or ""),
    )


def review_action_metadata(inputs: ReviewActionInputs) -> dict[str, Any]:
    """Return the metadata payload recorded for applied review decisions.

    Args:
        inputs: Merged review-action inputs used by the workflow.

    Returns:
        JSON-serializable review-action metadata for Dagster and CLI reports.
    """

    return {
        "approved_set_ids": inputs.approved_set_ids,
        "rejected_set_ids": inputs.rejected_set_ids,
        "ignored_set_ids": inputs.ignored_set_ids,
        "ignored_relative_set_paths": inputs.ignored_relative_set_paths,
        "block_overrides": inputs.block_overrides,
        "route_overrides": inputs.route_overrides,
        "review_sheet_path": inputs.review_sheet_path,
    }


__all__ = [
    "ReviewActionInputs",
    "review_action_inputs_from_request",
    "review_action_metadata",
]
