"""Apply normalized operator review decisions to intake-report candidates.

This module owns top-level ignore, override, split, and rejection routing between parsed
operator decisions and the approval-manifest writer. Candidate mutation and split-child
materialization live in their direct owner modules.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from ingestion.review import review_action_candidate_updates as _candidate_updates
from ingestion.review import review_action_split_sets as _split_sets
from ingestion.contracts.report_sets import report_relative_set_path, report_set_id
from ingestion.contracts.sorting_candidates import mutable_sorting_candidate
from common.io.json_helpers import clone_json_object


def apply_review_actions(
    report: Mapping[str, Any],
    *,
    rejected_set_ids: Sequence[str] = (),
    ignored_set_ids: Sequence[str] = (),
    ignored_relative_set_paths: Sequence[str] = (),
    block_overrides: Mapping[str, str] | None = None,
    route_overrides: Mapping[str, str] | None = None,
    split_block_overrides: Mapping[str, Sequence[str]] | None = None,
    review_notes: Mapping[str, str] | None = None,
    reviewed_by: str | None = None,
) -> dict[str, Any]:
    """Return an intake report amended with operator review decisions.

    The returned report is a JSON-style deep copy of ``report``. Rejections mark candidates as
    rejected, block overrides update destination fields, and split overrides create one ready
    candidate per reviewed block assignment.

    Args:
        report: Intake report containing ``sets`` entries and optional sorting candidates.
        rejected_set_ids: Set IDs to mark rejected.
        ignored_set_ids: Set IDs to remove from the amended report.
        ignored_relative_set_paths: Exact relative set paths to remove from the amended report.
        block_overrides: Set-id to reviewed block-id mapping for single-block overrides.
        route_overrides: Set-id to reviewed UGCS route-id mapping.
        split_block_overrides: Set-id to reviewed block-id sequences for mixed-block splits.
        review_notes: Optional notes recorded under each candidate's ``operator_review`` field.
        reviewed_by: Optional operator identity recorded under review metadata.

    Returns:
        Amended intake-report dictionary suitable for approval-manifest generation.

    Raises:
        TypeError: If ``report`` contains values that cannot be JSON-serialized for the deep
            copy.

    Examples:
        >>> updated = apply_review_actions(
        ...     {"sets": [{"set_id": "set-a", "sorting_candidate": {"reasons": []}}]},
        ...     rejected_set_ids=["set-a"],
        ... )
        >>> updated["sets"][0]["sorting_candidate"]["status"]
        'rejected'
    """

    rejected = set(rejected_set_ids)
    ignored_ids = set(ignored_set_ids)
    ignored_paths = set(ignored_relative_set_paths)
    overrides = dict(block_overrides or {})
    routes = dict(route_overrides or {})
    if set(routes) & (set(overrides) | set(split_block_overrides or {})):
        raise ValueError("a set cannot have both route and block overrides")
    splits = {set_id: list(blocks) for set_id, blocks in (split_block_overrides or {}).items()}
    notes = dict(review_notes or {})
    amended = clone_json_object(report)
    amended_sets = []
    for item in amended.get("sets", []):
        set_id = report_set_id(item)
        relative_set_path = report_relative_set_path(item)
        if set_id in ignored_ids or relative_set_path in ignored_paths:
            continue
        candidate = mutable_sorting_candidate(item)
        if set_id in splits:
            amended_sets.extend(
                _split_sets.split_set_candidates(
                    item,
                    splits[set_id],
                    reviewed_by,
                    notes.get(set_id),
                )
            )
            continue
        if set_id in overrides:
            _candidate_updates.apply_block_override(
                item,
                candidate,
                overrides[set_id],
                reviewed_by,
                notes.get(set_id),
            )
        if set_id in routes:
            _candidate_updates.apply_route_override(
                item, candidate, routes[set_id], reviewed_by, notes.get(set_id)
            )
        if set_id in rejected:
            candidate["status"] = "rejected"
            reasons = list(candidate.get("reasons") or [])
            reasons.append("operator rejected this sorting candidate")
            candidate["reasons"] = sorted(set(str(reason) for reason in reasons))
            candidate["operator_review"] = {
                "action": "reject",
                "reviewed_by": reviewed_by,
                "notes": notes.get(set_id, ""),
            }
        amended_sets.append(item)
    amended["sets"] = amended_sets
    if "review_queue" in amended:
        amended["review_queue"] = [
            item
            for item in amended.get("review_queue", [])
            if report_set_id(item) not in ignored_ids
            and report_relative_set_path(item) not in ignored_paths
        ]
    return amended


__all__ = ["apply_review_actions"]
