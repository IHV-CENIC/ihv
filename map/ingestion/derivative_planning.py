"""Orchestrate derivative planning for organized map-ingestion reports.

Product rules and modality-specific planned-Job payloads live in
:mod:`map.ingestion.derivative_products`. This module owns set eligibility, source identity,
report metadata updates, planning events, and report summaries.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion.derived_product_links import vegetation_index_product_links
from map.ingestion.derivative_products import DerivativeSource, build_derivative_jobs
from map.ingestion.report_sets import report_set_id, report_source_bucket
from map.ingestion.report_update_helpers import updated_report_payload
from map.ingestion.sorting_candidates import (
    SORTING_CANDIDATE_NOT_READY_REASON,
    is_ready_sorting_candidate,
    sorting_candidate,
)
from map.ingestion.summary_helpers import sorted_string_counts
from scripts.s3_uri import s3_uri
from scripts.text_values import stripped_text as _stripped_text


def plan_derivatives_for_report(report: Mapping[str, Any]) -> dict[str, Any]:
    """Add deterministic derivative job plans to an organized intake report.

    Args:
        report: Asset-organized intake report with ready sorting candidates and asset classes.

    Returns:
        Deep-copied report with per-set derivative metadata, a top-level ``derivative_jobs``
        collection, and summary counts by product type, required tool, and skip reason.

    Examples:
        >>> updated = plan_derivatives_for_report({"source": {}, "sets": []})
        >>> updated["summary"]["derivative_generation"]["planned_product_count"]
        0
    """

    bucket = report_source_bucket(report)
    sets: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    jobs: list[dict[str, Any]] = []
    for item in report.get("sets", []):
        planned_set, set_jobs, event = _plan_set_derivatives(item, bucket=bucket)
        sets.append(planned_set)
        jobs.extend(set_jobs)
        events.append(event)

    return updated_report_payload(
        report,
        sets=sets,
        summary_updates={"derivative_generation": _derivative_summary(events, jobs)},
        extra_sections={"derivative_jobs": jobs},
    )


def _plan_set_derivatives(
    item: Mapping[str, Any],
    *,
    bucket: str,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    """Return one set with derivative metadata, planned jobs, and its event row."""

    media_set = copy.deepcopy(dict(item))
    if not is_ready_sorting_candidate(media_set):
        return (
            media_set,
            [],
            _event(
                media_set,
                "skipped",
                SORTING_CANDIDATE_NOT_READY_REASON,
            ),
        )

    source = _derivative_source(media_set, bucket=bucket)
    if source is None:
        return media_set, [], _event(media_set, "skipped", "missing_source_prefix")

    set_jobs = build_derivative_jobs(source, bucket=bucket)
    if not set_jobs:
        return media_set, [], _event(media_set, "skipped", "unsupported_asset_class")

    vegetation_links = vegetation_index_product_links(set_jobs)
    metadata = dict(media_set.get("extracted_metadata") or {})
    derivative_generation = {
        "planned_product_count": len(set_jobs),
        "planned_products": [
            {
                "destination_prefix": job["destination_prefix"],
                "product_name": job["product_name"],
                "product_type": job["product_type"],
                "required_tool": job["required_tool"],
            }
            for job in set_jobs
        ],
        "source_prefix": source.source_prefix,
        "status": "planned",
    }
    if vegetation_links:
        derivative_generation["vegetation_index_product_count"] = len(vegetation_links)
        metadata["vegetation_index_products"] = vegetation_links
    metadata["derivative_generation"] = derivative_generation
    media_set["extracted_metadata"] = metadata
    return (
        media_set,
        set_jobs,
        _event(
            media_set,
            "planned",
            None,
            product_count=len(set_jobs),
        ),
    )


def _derivative_source(
    item: Mapping[str, Any],
    *,
    bucket: str,
) -> DerivativeSource | None:
    """Return shared derivative source facts, or ``None`` without a canonical prefix.

    Args:
        item: Asset-organized media-set record with sorting-candidate evidence.
        bucket: Source S3 bucket used when the candidate omits its destination URI.

    Returns:
        Immutable facts consumed by every planned product, or ``None`` when the item has no
        canonical derivative input prefix.
    """

    candidate = sorting_candidate(item)
    metadata = dict(item.get("extracted_metadata") or {})
    organization = dict(metadata.get("asset_organization") or {})
    source_prefix = _stripped_text(
        candidate.get("destination_prefix") or organization.get("destination_prefix")
    )
    if not source_prefix:
        return None
    classification = dict(item.get("classification") or {})
    asset_class = _stripped_text(item.get("asset_class") or classification.get("asset_class"))
    source_uri = (
        str(candidate["destination_uri"])
        if candidate.get("destination_uri")
        else s3_uri(bucket, source_prefix)
    )
    return DerivativeSource(
        asset_class=asset_class,
        set_id=report_set_id(item),
        source_prefix=source_prefix,
        source_uri=source_uri,
    )


def _derivative_summary(
    events: Sequence[Mapping[str, Any]],
    jobs: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Summarize planned derivative jobs and skipped media sets."""

    planned = [event for event in events if event.get("status") == "planned"]
    skipped = [event for event in events if event.get("status") == "skipped"]
    return {
        "by_product_type": sorted_string_counts(
            str(job.get("product_type") or "") for job in jobs
        ),
        "by_required_tool": sorted_string_counts(
            str(job.get("required_tool") or "") for job in jobs
        ),
        "by_skip_reason": sorted_string_counts(
            str(event.get("reason") or "") for event in skipped
        ),
        "planned_product_count": len(jobs),
        "planned_set_count": len(planned),
        "set_count": len(events),
        "skipped_set_count": len(skipped),
    }


def _event(
    item: Mapping[str, Any],
    status: str,
    reason: str | None,
    *,
    product_count: int = 0,
) -> dict[str, Any]:
    """Build an internal derivative-planning event row for one media set."""

    return {
        "product_count": product_count,
        "reason": reason,
        "set_id": report_set_id(item),
        "status": status,
    }


__all__ = ["plan_derivatives_for_report"]
