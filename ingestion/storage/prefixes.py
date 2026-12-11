"""IHV S3 prefix helpers for map ingestion."""

from __future__ import annotations

from datetime import date
from pathlib import PurePosixPath

from ingestion.catalog.dataset_contracts import DatasetRecord
from ingestion.storage.media_storage_paths import published_set_prefix
from ingestion.spatial.spatial_boundary_labels import (
    route_directory_name,
    block_directory_name,
    canonical_block_id,
)

DEFAULT_ROOT = "IHV"
NON_BLOCK_SORTED_DESTINATIONS = frozenset({"OFFICE", "CREEK"})


def sorted_location_prefix(sorted_prefix: str, location: str) -> str:
    """Place a block or named collection beneath its canonical sorted root.

    Args:
        sorted_prefix: Sorted root or its BLOCKS collection prefix.
        location: Reviewed block or named non-block collection.

    Returns:
        A location prefix with a trailing slash. OFFICE and CREEK are siblings of BLOCKS.
    """

    prefix = sorted_prefix.strip("/")
    name = block_directory_name(location)
    if name.upper() in NON_BLOCK_SORTED_DESTINATIONS:
        prefix = prefix.removesuffix("/BLOCKS")
        name = name.upper()
    elif prefix.endswith("/SORTED"):
        prefix += "/BLOCKS"
    return append_prefix_tail(prefix, name)


def sorted_set_prefix(
    block_id: str,
    capture_date: str,
    source: str,
    set_name: str,
    *,
    root: str = DEFAULT_ROOT,
) -> str:
    """Return the canonical sorted source-set prefix.

    Args:
        block_id: Canonical block identifier for the dataset.
        capture_date: Capture date segment used in the sorted hierarchy.
        source: Source-system segment such as ``drone`` or ``camera``.
        set_name: Sorted-set name or nested set tail to place under the source segment.
        root: Top-level S3 prefix root, defaulting to ``IHV``.

    Returns:
        The normalized ``IHV/SORTED/BLOCKS/BLOCK/DATE/SOURCE/set/`` prefix.
    """

    return _join_prefix(
        *_path_tail(sorted_location_prefix(f"{root}/SORTED/BLOCKS", block_id)),
        capture_date,
        source,
        *_path_tail(set_name),
    )


def processed_prefix(
    block_id: str,
    capture_date: str,
    source: str,
    product_name: str,
    *,
    set_name: str,
    root: str = DEFAULT_ROOT,
) -> str:
    """Place a product beneath its source set in the published tree.

    Args:
        block_id: Reviewed block or named collection.
        capture_date: Capture date of the source set.
        source: Source-system directory name.
        product_name: Single product directory name.
        set_name: Source capture-set directory name.
        root: Top-level S3 prefix root.

    Returns:
        Published source-set prefix followed by derivatives and the product name.
    """
    raw = sorted_set_prefix(block_id, capture_date, source, set_name)
    published = published_set_prefix(raw)
    return append_prefix_tail(
        _clean_segment(root) + published.removeprefix(DEFAULT_ROOT),
        "derivatives",
        product_name,
    )


def unsorted_set_prefix(set_name: str, *, root: str = "IHV_UPLOAD") -> str:
    """Return the canonical unsorted source-set prefix.

    Args:
        set_name: Original set identifier or nested set tail used before a block assignment
            exists.
        root: Intake S3 prefix root, defaulting to ``IHV_UPLOAD``.

    Returns:
        The normalized intake dataset prefix.
    """

    return _join_prefix(root, "_unsorted", *_path_tail(set_name))


def dataset_storage_prefix(record: DatasetRecord, *, product_name: str | None = None) -> str:
    """Return the best IHV prefix for a dataset record.

    Args:
        record: Dataset metadata used to decide whether the record is sorted or unsorted.
        product_name: Optional derived product name to route into the processed-output slot.

    Records without an assigned block are routed to the unsorted set area. Derived products use
    the matching published source-set directory.

    Returns:
        The canonical storage prefix for the dataset record.
    """

    if product_name:
        raw = str(record.data.get("ihv_storage_prefix") or dataset_storage_prefix(record))
        return append_prefix_tail(published_set_prefix(raw), "derivatives", product_name)
    set_name = str(record.data.get("set_name") or record.dataset_id)
    route_id = str(record.data.get("route_boundary_id") or "")
    if route_id:
        return sorted_route_set_prefix(route_id, record.capture_date, record.source, set_name)
    if not record.block_id:
        return unsorted_set_prefix(set_name)
    return sorted_set_prefix(record.block_id, record.capture_date, record.source, set_name)


def append_prefix_tail(prefix: str, *tail: str) -> str:
    """Append normalized tail segments to an existing S3-style prefix.

    Args:
        prefix: Existing prefix that may already contain slash-delimited path segments.
        *tail: Additional single-segment path components to append.

    Returns:
        The normalized prefix with a trailing slash.

    Raises:
        ValueError: If any tail segment is empty or contains ``/`` after stripping.
    """

    parts = [str(prefix).strip().strip("/"), *[_clean_segment(part) for part in tail]]
    return "/".join(part for part in parts if part) + "/"


def _join_prefix(*parts: str) -> str:
    """Join normalized prefix segments and ensure a trailing slash.

    Args:
        *parts: Prefix segments to normalize and join.

    Returns:
        The slash-delimited S3 prefix with a trailing slash.
    """

    clean_parts = [_clean_segment(part) for part in parts]
    return "/".join(clean_parts) + "/"


def _path_tail(value: str) -> list[str]:
    """Split a nested set tail into slash-free prefix segments."""

    return [part for part in str(value).split("/") if part.strip()]


def _clean_segment(value: str) -> str:
    """Normalize one S3 prefix segment and reject invalid values.

    Args:
        value: Raw prefix segment value.

    Returns:
        The stripped, slash-free segment.

    Raises:
        ValueError: If the segment is empty after stripping or still contains ``/``.
    """

    cleaned = str(value).strip().strip("/")
    if not cleaned:
        raise ValueError("S3 prefix segments must not be empty")
    if "/" in cleaned:
        raise ValueError(f"S3 prefix segment contains '/': {value}")
    return cleaned


def sorted_route_set_prefix(
    route_boundary_id: str,
    capture_date: str,
    source: str,
    set_name: str,
    *,
    root: str = "IHV",
) -> str:
    """Return a validated route-set prefix below the sorted UGCS collection."""

    date.fromisoformat(capture_date)
    if not route_boundary_id.strip():
        raise ValueError("sorted route ID must not be empty")
    for value in (route_boundary_id, source, set_name):
        if (
            any(part in {".", ".."} for part in value.split("/"))
            or PurePosixPath(value).is_absolute()
        ):
            raise ValueError("sorted route paths must not contain traversal")
    return _join_prefix(
        root,
        "SORTED",
        "UGCS",
        *_path_tail(route_directory_name(route_boundary_id)),
        capture_date,
        source,
        *_path_tail(set_name),
    )


def sorted_collection_path(relative_path: str, sorted_prefix: str) -> str:
    """Retain route identity when parsing a path from a collection-specific scan."""

    if sorted_prefix.rstrip("/").endswith("/UGCS"):
        return "UGCS/" + relative_path.strip("/")
    return relative_path


def sorted_block_path_parts(relative_path: str, path_block: str) -> tuple[str, str]:
    """Validate a physical-block correction path from either supported scan root."""

    path = relative_path.removeprefix("BLOCKS/")
    parts = path.split("/", 1)
    if (
        len(parts) != 2
        or not path_block
        or canonical_block_id(parts[0]) != canonical_block_id(path_block)
    ):
        raise ValueError(f"relative path does not start with path_block: {relative_path}")
    return parts[0], parts[1]
