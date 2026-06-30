"""Plan derivative products for organized map-ingestion reports.

The planner only creates deterministic job descriptions. It does not run GDAL, ffmpeg,
OpenDroneMap, or I360 stitching tools; later stages can inspect the planned jobs and decide
which products to execute.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from map.ingestion.derived_product_links import vegetation_index_product_links
from map.ingestion.prefixes import append_prefix_tail
from map.ingestion.report_update_helpers import updated_report_payload
from map.ingestion.report_sets import report_set_id, report_source_bucket
from map.ingestion.s3_paths import s3_uri
from map.ingestion.sorting_candidates import (
    SORTING_CANDIDATE_NOT_READY_REASON,
    is_ready_sorting_candidate,
    sorting_candidate,
)
from map.ingestion.summary_helpers import sorted_string_counts
from map.ingestion.value_helpers import stripped_text
from scripts.json_helpers import write_json


@dataclass(frozen=True)
class DerivativeProductRule:
    """Describe one derivative product generated for a source media-set class.

    Attributes:
        product_name: Stable product label used in job IDs and destination prefixes.
        product_type: Normalized product category used in summaries and downstream routing.
        required_tool: External tool or service expected to produce the derivative.
    """

    product_name: str
    product_type: str
    required_tool: str


DERIVATIVE_RULES: dict[str, tuple[DerivativeProductRule, ...]] = {
    "drone_multispectral": (
        DerivativeProductRule("cog", "cog", "gdal"),
        DerivativeProductRule("ndvi-cog", "ndvi_cog", "gdal"),
        DerivativeProductRule("thumbnail", "thumbnail", "ffmpeg"),
        DerivativeProductRule("odm", "odm_outputs", "opendronemap"),
    ),
    "drone_rgb_image": (
        DerivativeProductRule("cog", "cog", "gdal"),
        DerivativeProductRule("thumbnail", "thumbnail", "ffmpeg"),
        DerivativeProductRule("odm", "odm_outputs", "opendronemap"),
    ),
    "drone_rgb_video": (
        DerivativeProductRule("thumbnail", "thumbnail", "ffmpeg"),
        DerivativeProductRule("frame-samples", "frame_samples", "ffmpeg"),
        DerivativeProductRule("proxy-video", "proxy_video", "ffmpeg"),
    ),
    "i360_row_video": (
        DerivativeProductRule("panorama", "panorama", "i360_stitcher"),
        DerivativeProductRule("thumbnail", "thumbnail", "ffmpeg"),
        DerivativeProductRule("frame-samples", "frame_samples", "ffmpeg"),
        DerivativeProductRule("proxy-video", "proxy_video", "ffmpeg"),
    ),
}


def plan_derivatives_for_report(report: Mapping[str, Any]) -> dict[str, Any]:
    """Add deterministic derivative job plans to an organized intake report.

    Args:
        report: Asset-organized intake report with ready sorting candidates and asset classes.

    Returns:
        Deep-copied report with per-set derivative metadata, a top-level `derivative_jobs`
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


def build_derivative_generation_report(report_path: str | Path) -> dict[str, Any]:
    """Load an organized intake report and append derivative job plans.

    Args:
        report_path: JSON asset-organization report to use as derivative-planning input.

    Returns:
        Report with deterministic derivative job plans.

    Raises:
        OSError: If the report cannot be read.
        json.JSONDecodeError: If the report is not valid JSON.
    """

    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    return plan_derivatives_for_report(report)


def write_derivative_generation_report(
    report_path: str | Path,
    output_path: str | Path,
) -> Path:
    """Write a derivative-generation report for a prepared intake report.

    Args:
        report_path: JSON asset-organization report to use as derivative-planning input.
        output_path: Destination for the derivative-generation report JSON.

    Returns:
        Path to the written derivative-generation report.

    Raises:
        OSError: If the input cannot be read or the output cannot be written.
        json.JSONDecodeError: If the input report is not valid JSON.
    """

    output = Path(output_path)
    report = build_derivative_generation_report(report_path)
    write_json(output, report, create_parents=True, sort_keys=True)
    return output


def _plan_set_derivatives(
    item: Mapping[str, Any],
    *,
    bucket: str,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    """Return one set with derivative metadata, its planned jobs, and its event row."""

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

    source_prefix = _source_prefix(media_set)
    if not source_prefix:
        return media_set, [], _event(media_set, "skipped", "missing_source_prefix")

    asset_class = _asset_class(media_set)
    rules = DERIVATIVE_RULES.get(asset_class, ())
    if not rules:
        return media_set, [], _event(media_set, "skipped", "unsupported_asset_class")

    set_jobs = [
        _job(media_set, rule, source_prefix=source_prefix, bucket=bucket) for rule in rules
    ]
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
        "source_prefix": source_prefix,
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


def _job(
    item: Mapping[str, Any],
    rule: DerivativeProductRule,
    *,
    source_prefix: str,
    bucket: str,
) -> dict[str, Any]:
    """Build one planned derivative job row for a media set and product rule."""

    destination_prefix = append_prefix_tail(
        source_prefix,
        "derivatives",
        rule.product_name,
    )
    set_id = report_set_id(item)
    return {
        "destination_prefix": destination_prefix,
        "destination_uri": s3_uri(bucket, destination_prefix),
        "job_id": f"{set_id}::{rule.product_name}",
        "product_name": rule.product_name,
        "product_type": rule.product_type,
        "required_tool": rule.required_tool,
        "set_id": set_id,
        "source_asset_class": _asset_class(item),
        "source_prefix": source_prefix,
        "source_uri": _source_uri(item, bucket, source_prefix),
        "status": "planned",
    }


def _source_prefix(item: Mapping[str, Any]) -> str:
    """Return the canonical source prefix for derivative outputs."""

    candidate = sorting_candidate(item)
    metadata = dict(item.get("extracted_metadata") or {})
    organization = dict(metadata.get("asset_organization") or {})
    return stripped_text(
        candidate.get("destination_prefix") or organization.get("destination_prefix")
    )


def _source_uri(item: Mapping[str, Any], bucket: str, source_prefix: str) -> str:
    """Return the source URI recorded on derivative job rows."""

    candidate = sorting_candidate(item)
    if candidate.get("destination_uri"):
        return str(candidate["destination_uri"])
    return s3_uri(bucket, source_prefix)


def _asset_class(item: Mapping[str, Any]) -> str:
    """Return the media-set asset class used to select derivative rules."""

    classification = dict(item.get("classification") or {})
    return stripped_text(item.get("asset_class") or classification.get("asset_class"))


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
