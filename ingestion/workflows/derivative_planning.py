"""Own complete derivative plans for organized map-ingestion reports.

Report loading and in-memory planning share one owner for source eligibility,
product rules, I360 processing contracts, report copies, events, and summaries.
Product selection and source facts remain private to these complete operations.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ingestion.workflows.derived_product_links import vegetation_index_product_links
from ingestion.storage.media_storage_paths import published_set_prefix
from ingestion.storage.prefixes import append_prefix_tail
from common.io.json_helpers import load_json_object
from ingestion.contracts.report_sets import report_set_id, report_source_bucket
from ingestion.review.report_update_helpers import updated_report_payload
from ingestion.contracts.sorting_candidates import (
    SORTING_CANDIDATE_NOT_READY_REASON,
    is_ready_sorting_candidate,
    sorting_candidate,
)
from ingestion.workflows.splat_capture_planning import build_splat_capture_plan
from common.values.summary_values import sorted_string_counts
from common.s3.uri import s3_uri
from common.values.numeric_values import nonnegative_int_or_none
from common.values.text_values import stripped_text as _stripped_text


@dataclass(frozen=True)
class _DerivativeSource:
    """Hold immutable source facts shared by every planned derivative product.

    Attributes:
        asset_class: Normalized source media class used to select derivative rules.
        set_id: Stable report identifier embedded in every product Job ID.
        source_prefix: Canonical source S3 prefix for derivative input.
        source_uri: Canonical source S3 URI recorded on each planned product row.
        total_size: Total source bytes of the set, or ``None`` when the report gives none.
    """

    asset_class: str
    set_id: str
    source_prefix: str
    source_uri: str
    total_size: int | None = None


@dataclass(frozen=True)
class _DerivativeProductRule:
    """Describe one derivative product generated for a source media-set class."""

    product_name: str
    product_type: str
    required_tool: str


_DERIVATIVE_RULES: dict[str, tuple[_DerivativeProductRule, ...]] = {
    "drone_multispectral": (
        _DerivativeProductRule("cog", "cog", "gdal"),
        _DerivativeProductRule("ndvi-cog", "ndvi_cog", "gdal"),
        _DerivativeProductRule("thumbnail", "thumbnail", "ffmpeg"),
        _DerivativeProductRule("odm", "odm_outputs", "opendronemap"),
    ),
    "drone_rgb_image": (
        _DerivativeProductRule("cog", "cog", "gdal"),
        _DerivativeProductRule("thumbnail", "thumbnail", "ffmpeg"),
        _DerivativeProductRule("odm", "odm_outputs", "opendronemap"),
    ),
    "drone_rgb_video": (
        _DerivativeProductRule("thumbnail", "thumbnail", "ffmpeg"),
        _DerivativeProductRule("frame-samples", "frame_samples", "ffmpeg"),
        _DerivativeProductRule("proxy-video", "proxy_video", "ffmpeg"),
    ),
    "i360_row_video": (
        _DerivativeProductRule("panorama", "panorama", "i360_media_sdk"),
        _DerivativeProductRule("thumbnail", "thumbnail", "ffmpeg"),
        _DerivativeProductRule("frame-samples", "frame_samples", "ffmpeg"),
        _DerivativeProductRule("proxy-video", "proxy_video", "ffmpeg"),
    ),
}


def _build_derivative_job(
    source: _DerivativeSource,
    rule: _DerivativeProductRule,
    *,
    bucket: str,
) -> dict[str, Any]:
    """Build one planned derivative Job row for a source and product rule."""

    destination_prefix = append_prefix_tail(
        published_set_prefix(source.source_prefix),
        "derivatives",
        rule.product_name,
    )
    job: dict[str, Any] = {
        "destination_prefix": destination_prefix,
        "destination_uri": s3_uri(bucket, destination_prefix),
        "job_id": f"{source.set_id}::{rule.product_name}",
        "product_name": rule.product_name,
        "product_type": rule.product_type,
        "required_tool": rule.required_tool,
        "set_id": source.set_id,
        "source_asset_class": source.asset_class,
        "source_prefix": source.source_prefix,
        "source_uri": source.source_uri,
        "status": "planned",
    }
    if source.asset_class == "i360_row_video" and rule.product_name == "panorama":
        job["outputs"] = _i360_stitch_outputs(destination_prefix, bucket=bucket)
        job["processing_contract"] = _i360_stitch_contract()
        # The stitch Job selects its CPU and memory class from the source bytes.
        if source.total_size:
            job["source_total_size"] = source.total_size
    return job


def _i360_stitch_outputs(destination_prefix: str, *, bucket: str) -> list[dict[str, str]]:
    """Return expected I360 files in publication order through one location builder."""

    return [
        _output(
            destination_prefix,
            relative_path,
            bucket=bucket,
            role=role,
            content_type=content_type,
        )
        for relative_path, role, content_type in (
            ("stabilized.mp4", "stitched_video", "video/mp4"),
            ("metadata/stabilized.ffprobe.json", "ffprobe_metadata", "application/json"),
            ("metadata/stabilized.exiftool.json", "exiftool_metadata", "application/json"),
            ("metadata/stabilized.validation.json", "validation_manifest", "application/json"),
        )
    ]


def _output(
    destination_prefix: str,
    relative_path: str,
    *,
    bucket: str,
    role: str,
    content_type: str,
) -> dict[str, str]:
    """Build one derivative output location row."""

    key = f"{destination_prefix}{relative_path}"
    return {
        "content_type": content_type,
        "key": key,
        "relative_path": relative_path,
        "role": role,
        "uri": s3_uri(bucket, key),
    }


def _i360_stitch_contract() -> dict[str, object]:
    """Return the processor contract for MediaSDK-backed I360 stitching."""

    return {
        "adapter": "ihv-i360-media-sdk-stitch",
        "bitrate_policy": "source_bitrate",
        "encoding": "h265",
        "execution_stages": ["source-download", "media-sdk-stitch", "publish"],
        "media_sdk_api": {
            "encoding": "EnableH265Encoder",
            "input": "SetInputPath",
            "output": "SetOutputPath",
            "output_size": "SetOutputSize",
            "stabilization": "EnableFlowState",
            "stitch_type": "SetStitchType",
        },
        "metadata_policy": "preserve_gps_and_gyro_on_stitched_mp4",
        "projection": "equirectangular",
        "segment_merge": "ffmpeg_concat_copy",
        "source_file_globs": ["*.insv", "*.INSV"],
        "source_grouping": "pair_common_00_10_insv_tracks",
        "stabilization": "flowstate",
        "stitch_type": "aiflow",
    }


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
        extra_sections={
            "derivative_jobs": jobs,
            "splat_workflow": build_splat_capture_plan([report]),
        },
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

    set_jobs = [
        _build_derivative_job(source, rule, bucket=bucket)
        for rule in _DERIVATIVE_RULES.get(source.asset_class, ())
    ]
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
) -> _DerivativeSource | None:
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
    return _DerivativeSource(
        asset_class=asset_class,
        set_id=report_set_id(item),
        source_prefix=source_prefix,
        source_uri=source_uri,
        total_size=nonnegative_int_or_none(item.get("total_size")),
    )


def _derivative_summary(
    events: Sequence[Mapping[str, Any]],
    jobs: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Count planned events directly and summarize jobs and skipped media sets."""

    planned_count = sum(event.get("status") == "planned" for event in events)
    skipped = [event for event in events if event.get("status") == "skipped"]
    return {
        "by_product_type": sorted_string_counts(job.get("product_type") or "" for job in jobs),
        "by_required_tool": sorted_string_counts(
            job.get("required_tool") or "" for job in jobs
        ),
        "by_skip_reason": sorted_string_counts(event.get("reason") or "" for event in skipped),
        "planned_product_count": len(jobs),
        "planned_set_count": planned_count,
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


def build_derivative_generation_report(report_path: str | Path) -> dict[str, object]:
    """Load an organized intake report and append derivative job plans.

    Args:
        report_path: JSON asset-organization report to use as derivative-planning input.

    Returns:
        Report with deterministic derivative job plans.

    Raises:
        OSError: If the report cannot be read.
        json.JSONDecodeError: If the report is not valid JSON.
        ValueError: If the report is not an object.
    """

    report = load_json_object(Path(report_path))
    return plan_derivatives_for_report(report)


__all__ = ["build_derivative_generation_report", "plan_derivatives_for_report"]
