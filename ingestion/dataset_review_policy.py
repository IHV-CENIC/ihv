"""Decide when a validated map dataset requires operator review."""

from __future__ import annotations

from ingestion.dataset_contracts import DatasetRecord as _DatasetRecord


def dataset_review_reasons(record: _DatasetRecord) -> list[str]:
    """Return stable review reasons for incomplete or ambiguous dataset metadata.

    Args:
        record: Validated dataset whose catalog readiness should be evaluated.

    Returns:
        Human-readable reasons that require an operator review record.
    """

    reasons: list[str] = []
    if record.processing_state == "needs_review":
        reasons.append("processing_state is needs_review")
    if (
        record.asset_class != "sensor_timeseries"
        and not record.block_id
        and not record.data.get("route_boundary_id")
    ):
        reasons.append("missing block_id for spatial media")
    if record.asset_class != "sensor_timeseries" and record.data.get("bbox") is None:
        reasons.append("missing bbox for spatial media")
    if record.data.get("assignment_confidence") in {"low", "needs_review"}:
        reasons.append("low or review-needed assignment confidence")
    if record.data.get("review_notes"):
        reasons.append("review_notes present")
    return reasons


__all__ = ["dataset_review_reasons"]
