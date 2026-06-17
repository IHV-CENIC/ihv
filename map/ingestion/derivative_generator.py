"""Derivative-generation planning for map ingestion reports."""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from map.ingestion.summary_helpers import sorted_string_counts
from scripts.json_helpers import write_json


@dataclass(frozen=True)
class DerivativeProductRule:
    """One planned derivative product for a source media-set class."""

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
    """Add deterministic derivative job plans to an organized intake report."""

    bucket = str(dict(report.get("source") or {}).get("bucket") or "")
    sets: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    jobs: list[dict[str, Any]] = []
    for item in report.get("sets", []):
        planned_set, set_jobs, event = _plan_set_derivatives(item, bucket=bucket)
        sets.append(planned_set)
        jobs.extend(set_jobs)
        events.append(event)

    updated = copy.deepcopy(dict(report))
    summary = dict(updated.get("summary") or {})
    summary["derivative_generation"] = _derivative_summary(events, jobs)
    updated["summary"] = summary
    updated["derivative_jobs"] = jobs
    updated["sets"] = sets
    return updated


def build_derivative_generation_report(report_path: str | Path) -> dict[str, Any]:
    """Load an organized intake report and append derivative job plans."""

    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    return plan_derivatives_for_report(report)


def write_derivative_generation_report(
    report_path: str | Path,
    output_path: str | Path,
) -> Path:
    """Write a derivative-generation report for a prepared intake report."""

    output = Path(output_path)
    report = build_derivative_generation_report(report_path)
    write_json(output, report, create_parents=True, sort_keys=True)
    return output


def _plan_set_derivatives(
    item: Mapping[str, Any],
    *,
    bucket: str,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    media_set = copy.deepcopy(dict(item))
    candidate = dict(media_set.get("sorting_candidate") or {})
    if candidate.get("status") != "ready":
        return media_set, [], _event(media_set, "skipped", "sorting_candidate_not_ready")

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
    metadata = dict(media_set.get("extracted_metadata") or {})
    metadata["derivative_generation"] = {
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
    destination_prefix = _join_prefix(source_prefix, "derivatives", rule.product_name)
    set_id = str(item.get("set_id") or "")
    return {
        "destination_prefix": destination_prefix,
        "destination_uri": _s3_uri(bucket, destination_prefix),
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
    candidate = dict(item.get("sorting_candidate") or {})
    metadata = dict(item.get("extracted_metadata") or {})
    organization = dict(metadata.get("asset_organization") or {})
    return _text(candidate.get("destination_prefix") or organization.get("destination_prefix"))


def _source_uri(item: Mapping[str, Any], bucket: str, source_prefix: str) -> str:
    candidate = dict(item.get("sorting_candidate") or {})
    if candidate.get("destination_uri"):
        return str(candidate["destination_uri"])
    return _s3_uri(bucket, source_prefix)


def _asset_class(item: Mapping[str, Any]) -> str:
    classification = dict(item.get("classification") or {})
    return _text(item.get("asset_class") or classification.get("asset_class"))


def _derivative_summary(
    events: Sequence[Mapping[str, Any]],
    jobs: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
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
    return {
        "product_count": product_count,
        "reason": reason,
        "set_id": str(item.get("set_id") or ""),
        "status": status,
    }


def _join_prefix(prefix: str, *tail: str) -> str:
    parts = [prefix.strip().strip("/"), *[_clean_segment(part) for part in tail]]
    return "/".join(part for part in parts if part) + "/"


def _clean_segment(value: str) -> str:
    return str(value).strip().strip("/")


def _s3_uri(bucket: str, prefix: str) -> str:
    return f"s3://{bucket}/{prefix}" if bucket else prefix


def _text(value: Any) -> str:
    return str(value).strip() if value is not None else ""
