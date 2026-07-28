"""Plan deterministic derivative products for organized map-ingestion reports."""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from map.ingestion.derived_product_links import vegetation_index_product_links
from map.ingestion.prefixes import append_prefix_tail
from map.ingestion.report_sets import report_set_id, report_source_bucket
from map.ingestion.report_update_helpers import updated_report_payload
from map.ingestion.s3_paths import s3_uri
from map.ingestion.sorting_candidates import (
    SORTING_CANDIDATE_NOT_READY_REASON,
    is_ready_sorting_candidate,
    sorting_candidate,
)
from map.ingestion.summary_helpers import sorted_string_counts
from map.ingestion.value_helpers import stripped_text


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


@dataclass(frozen=True)
class _DerivativeSource:
    """Hold immutable source facts shared by every planned derivative product.

    Attributes:
        asset_class: Normalized source media class used to select derivative rules.
        set_id: Stable report identifier embedded in every product Job ID.
        source_prefix: Canonical source S3 prefix for derivative input.
        source_uri: Canonical source S3 URI recorded on each planned product row.
    """

    asset_class: str
    set_id: str
    source_prefix: str
    source_uri: str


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
        DerivativeProductRule("panorama", "panorama", "i360_media_sdk"),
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

    rules = DERIVATIVE_RULES.get(source.asset_class, ())
    if not rules:
        return media_set, [], _event(media_set, "skipped", "unsupported_asset_class")

    set_jobs = [_job(source, rule, bucket=bucket) for rule in rules]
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


def _job(
    source: _DerivativeSource,
    rule: DerivativeProductRule,
    *,
    bucket: str,
) -> dict[str, Any]:
    """Build one planned derivative job row for a media set and product rule."""

    destination_prefix = append_prefix_tail(
        source.source_prefix,
        "derivatives",
        rule.product_name,
    )
    job = {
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
    return job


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
    source_prefix = stripped_text(
        candidate.get("destination_prefix") or organization.get("destination_prefix")
    )
    if not source_prefix:
        return None
    classification = dict(item.get("classification") or {})
    asset_class = stripped_text(item.get("asset_class") or classification.get("asset_class"))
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
    )


def _i360_stitch_outputs(destination_prefix: str, *, bucket: str) -> list[dict[str, str]]:
    """Return the expected published files for one stitched I360 panorama job."""

    return [
        _output(
            destination_prefix,
            "stabilized.mp4",
            bucket=bucket,
            role="stitched_video",
            content_type="video/mp4",
        ),
        _output(
            destination_prefix,
            "metadata/stabilized.ffprobe.json",
            bucket=bucket,
            role="ffprobe_metadata",
            content_type="application/json",
        ),
        _output(
            destination_prefix,
            "metadata/stabilized.exiftool.json",
            bucket=bucket,
            role="exiftool_metadata",
            content_type="application/json",
        ),
        _output(
            destination_prefix,
            "metadata/stabilized.validation.json",
            bucket=bucket,
            role="validation_manifest",
            content_type="application/json",
        ),
    ]


def _output(
    destination_prefix: str,
    relative_path: str,
    *,
    bucket: str,
    role: str,
    content_type: str,
) -> dict[str, str]:
    """Return one derivative output location row."""

    key = f"{destination_prefix}{relative_path}"
    return {
        "content_type": content_type,
        "key": key,
        "relative_path": relative_path,
        "role": role,
        "uri": s3_uri(bucket, key),
    }


def _i360_stitch_contract() -> dict[str, object]:
    """Return the processor contract for Media-SDK-backed I360 stitching."""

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


__all__ = ["DerivativeProductRule", "plan_derivatives_for_report"]
