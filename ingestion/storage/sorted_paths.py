"""Parse sorted S3 media prefixes into map dataset metadata."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ingestion.storage.prefixes import sorted_collection_path
from ingestion.spatial.spatial_boundary_labels import (
    canonical_route_boundary_id,
    canonical_block_id,
    block_alias,
    route_boundary_metadata,
)
from ingestion.contracts.source_normalization import normalize_source
from ingestion.contracts.sorted_media_scan_contracts import SortedMediaSet
from storage.s3.s3_uri import s3_uri as _s3_uri
from common.values.text_values import identifier_slug as _identifier_slug

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class SortedPathParts:
    """Structured fields parsed from a sorted-media parent prefix.

    Attributes:
        relative_set_path: Normalized set path relative to the BLOCKS scan root.
        block_id: Vineyard block identifier parsed from the path, if present.
        capture_date: Capture date parsed from the path in ``YYYY-MM-DD`` form, if present.
        source: Source token following the capture date, such as ``m3m`` or ``i360``.
        set_name: Stable set name derived from the path tail.
        review_notes: Human-readable notes describing any missing or inferred path metadata.
    """

    relative_set_path: str
    block_id: str | None
    capture_date: str | None
    source: str | None
    set_name: str
    review_notes: tuple[str, ...] = ()
    route_boundary_id: str | None = None


def parse_sorted_set_path(relative_set_path: str) -> SortedPathParts:
    """Parse a sorted-media parent path into structured metadata fields.

    Args:
        relative_set_path: Sorted-media path relative to the BLOCKS scan root.

    Returns:
        A ``SortedPathParts`` record containing the parsed block, capture date, source, set
        name, and any review notes for incomplete paths.
    """

    path = relative_set_path.strip("/")
    parts = [item for item in path.split("/") if item]
    route_collection = bool(parts and parts[0] == "UGCS")
    if parts and parts[0] in {"BLOCKS", "UGCS"}:
        parts = parts[1:]
    review_notes: list[str] = []
    if not parts:
        return SortedPathParts(path, None, None, None, "unknown", ("empty sorted path",))

    date_index = _date_index(parts)
    if date_index is None:
        review_notes.append("missing YYYY-MM-DD capture date in sorted path")
        block_id = parts[0] if parts else None
        set_name = parts[-1] if parts else "unknown"
        return SortedPathParts(
            path,
            None if route_collection or block_id is None else canonical_block_id(block_id),
            None,
            None,
            set_name,
            tuple(review_notes),
            route_boundary_id=canonical_route_boundary_id(block_id)
            if route_collection and block_id
            else None,
        )

    block_id = "/".join(parts[:date_index]) or None
    capture_date = parts[date_index]
    tail = parts[date_index + 1 :]
    source = normalize_source(tail[0]) if tail else None
    set_name = "/".join(tail[1:]) if len(tail) > 1 else (block_id or "unknown")
    if block_id is None:
        review_notes.append("missing block before capture date in sorted path")
    if source is None:
        review_notes.append("missing source after capture date in sorted path")
    return SortedPathParts(
        path,
        None if route_collection or block_id is None else canonical_block_id(block_id),
        capture_date,
        source,
        set_name,
        tuple(review_notes),
        route_boundary_id=canonical_route_boundary_id(block_id)
        if route_collection and block_id
        else None,
    )


def dataset_metadata_from_sorted_set(
    media_set: SortedMediaSet,
    *,
    asset_class: str,
    modality: str,
) -> dict[str, Any]:
    """Build a dataset metadata record from a sorted S3 media-set group.

    Classification is intentionally supplied by the caller. This parser owns the path-derived
    block/date/source/set fields and the stable dataset ID.

    Args:
        media_set: Sorted S3 media-set group to convert into dataset metadata.
        asset_class: Caller-supplied asset class assigned to the media set.
        modality: Caller-supplied modality assigned to the media set.

    Returns:
        A dataset metadata record containing stable identifiers, capture windows, source
        counts, and review notes when path metadata is incomplete.
    """

    root_prefix = media_set.set_prefix.removesuffix(media_set.relative_set_path).rstrip("/")
    parts = parse_sorted_set_path(
        sorted_collection_path(media_set.relative_set_path, root_prefix)
    )
    capture_date = parts.capture_date or _date_from_modified(media_set.latest_modified)
    review_notes = list(parts.review_notes)
    if parts.capture_date is None and capture_date is not None:
        review_notes.append("capture date inferred from latest S3 LastModified")
    processing_state = "needs_review" if review_notes else "sorted"
    capture_start = f"{capture_date}T00:00:00Z" if capture_date else "1970-01-01T00:00:00Z"
    capture_end = f"{capture_date}T23:59:59Z" if capture_date else "1970-01-01T23:59:59Z"
    source = parts.source or "unknown"
    dataset_id = _dataset_id(asset_class, parts, media_set)
    record = {
        "dataset_id": dataset_id,
        "asset_class": asset_class,
        "modality": modality,
        "source": source,
        "capture_start": capture_start,
        "capture_end": capture_end,
        "bbox": None,
        "storage_uri": _s3_uri(media_set.bucket, f"{media_set.set_prefix}/"),
        "processing_state": processing_state,
        "block_id": parts.block_id,
        **({"block_alias": block_alias(parts.block_id)} if parts.block_id else {}),
        **(
            route_boundary_metadata(parts.route_boundary_id) if parts.route_boundary_id else {}
        ),
        "set_name": parts.set_name,
        "source_object_count": media_set.object_count,
        "source_total_size": media_set.total_size,
        "source_sample_keys": list(media_set.sample_keys),
    }
    if review_notes or capture_date is None:
        record["review_notes"] = "; ".join(review_notes or ["missing capture date"])
    return record


def _date_index(parts: list[str]) -> int | None:
    """Return the index of the first ``YYYY-MM-DD`` token in a path split.

    Args:
        parts: Individual path segments from a sorted-media prefix.

    Returns:
        The index of the first date-like segment, or ``None`` when no such segment exists.
    """
    for index, part in enumerate(parts):
        if DATE_RE.match(part):
            return index
    return None


def _date_from_modified(value: str | None) -> str | None:
    """Extract a date string from an S3 ``LastModified`` timestamp.

    Args:
        value: Timestamp string, typically in ISO 8601 form.

    Returns:
        The leading ``YYYY-MM-DD`` portion of ``value``, or ``None`` when no timestamp is
        available.
    """
    if not value:
        return None
    return value[:10]


def _dataset_id(
    asset_class: str,
    parts: SortedPathParts,
    media_set: SortedMediaSet,
) -> str:
    """Build a stable dataset identifier from parsed path fields.

    Args:
        asset_class: Normalized asset class chosen for the media set.
        parts: Parsed path fields for the media set.
        media_set: Source media-set record used when path metadata lacks a timestamp.

    Returns:
        A lowercase slug suitable for use as a stable dataset identifier.
    """
    fields = [
        asset_class,
        parts.capture_date or _date_from_modified(media_set.latest_modified) or "unknown-date",
        parts.block_id
        or ("ugcs-" + parts.route_boundary_id if parts.route_boundary_id else "unknown-block"),
        parts.source or "unknown-source",
        parts.set_name,
    ]
    slug = _identifier_slug("-".join(fields))
    return slug or "sorted-media-dataset"
