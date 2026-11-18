"""Decide when a validated map dataset requires operator review."""

from __future__ import annotations

from collections.abc import Mapping
import re

from ingestion.catalog.dataset_contracts import DatasetRecord as _DatasetRecord

_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")


def _reviewed_video_scope(record: _DatasetRecord) -> bool:
    """Accept an evidenced mixed or outside route without inventing one block ID."""
    if record.asset_class != "drone_rgb_video":
        return False
    marker = record.data.get("reviewed_spatial_scope")
    if not isinstance(marker, Mapping) or marker.get("status") != "accepted":
        return False
    if marker.get("kind") not in {"mixed_route", "outside_blocks"}:
        return False
    digest = marker.get("evidence_sha256")
    uri = marker.get("evidence_uri")
    if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
        return False
    if not isinstance(uri, str) or not uri.startswith("s3://"):
        return False
    metadata = record.data.get("source_metadata")
    if not isinstance(metadata, Mapping):
        return False
    segments = metadata.get("spatial_segments")
    if not isinstance(segments, list) or not segments:
        return False
    if any(
        not isinstance(segment, Mapping)
        or not isinstance(segment.get("area"), str)
        or type(segment.get("sample_count")) is not int
        or segment["sample_count"] <= 0
        for segment in segments
    ):
        return False
    path = record.data.get("capture_path")
    if not isinstance(path, Mapping) or path.get("type") != "LineString":
        return False
    geometry = record.data.get("geometry")
    if not isinstance(geometry, Mapping):
        return False
    if marker["kind"] == "outside_blocks":
        return geometry.get("type") == "Point" and all(
            segment["area"].startswith("outside ") for segment in segments
        )
    areas = {
        segment["area"] for segment in segments if not segment["area"].startswith("outside ")
    }
    return geometry.get("type") == "LineString" and len(areas) >= 2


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
        and not _reviewed_video_scope(record)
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
