"""Render the Dagster materialization preview for sorted catalog registration."""

from __future__ import annotations

from collections.abc import Mapping as _Mapping
from typing import Any as _Any

from ingestion.dagster.dagster_sorted_media_defaults import (
    sorted_media_store_root_default as _sorted_media_store_root_default,
)
from common.io.json_helpers import mapping_or_empty as _mapping
from storage.s3.s3_uri import s3_uri as _s3_uri


def _source_uri(source: _Mapping[str, _Any]) -> str:
    """Render an S3 source summary as a URI."""

    bucket = str(source.get("bucket") or "").strip("/")
    prefix = str(source.get("prefix") or "").strip("/")
    if bucket and prefix:
        return _s3_uri(bucket, f"{prefix}/")
    if bucket:
        return _s3_uri(bucket, "")
    return "unknown"


def sorted_media_registration_preview(summary: dict[str, _Any]) -> str:
    """Render a compact Dagster preview for sorted-media registration.

    Args:
        summary: Sorted-registration summary payload with source counts,
            catalog root, registered dataset IDs, and review-needed dataset IDs.

    Returns:
        Human-readable preview text for sorted-registration materialization
        metadata.
    """

    source = _mapping(summary.get("source"))
    registered = [str(item) for item in summary.get("registered_dataset_ids") or []]
    review = [str(item) for item in summary.get("review_needed_dataset_ids") or []]
    lines = [
        "Sorted media registration",
        f"Source: {_source_uri(source)}",
        f"Catalog root: {summary.get('store_root', _sorted_media_store_root_default())}",
        f"Objects scanned: {int(source.get('object_count', 0)):,}",
        f"Sets discovered: {int(source.get('set_count', 0)):,}",
        f"Sets selected: {int(summary.get('selected_set_count', 0)):,}",
        f"Registered: {int(summary.get('registered_count', 0)):,}",
        f"Needs review: {int(summary.get('review_needed_count', 0)):,}",
    ]
    if registered:
        lines.extend(["", f"Registered datasets (first {min(len(registered), 5)}):"])
        lines.extend(f"- {item}" for item in registered[:5])
    if review:
        lines.extend(["", f"Review datasets (first {min(len(review), 5)}):"])
        lines.extend(f"- {item}" for item in review[:5])
    return "\n".join(lines)


__all__ = ["sorted_media_registration_preview"]
