"""IHV S3 prefix helpers for map ingestion."""

from __future__ import annotations

from map.ingestion.dataset_contracts import DatasetRecord

DEFAULT_ROOT = "IHV"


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
        root,
        "SORTED",
        "BLOCKS",
        block_id,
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
    root: str = DEFAULT_ROOT,
) -> str:
    """Return the canonical processed-output prefix for derived products.

    Args:
        block_id: Canonical block identifier for the dataset.
        capture_date: Capture date segment used in the sorted hierarchy.
        source: Source-system segment such as ``drone`` or ``camera``.
        product_name: Derived product folder such as ``ndvi``.
        root: Top-level S3 prefix root, defaulting to ``IHV``.

    Returns:
        The normalized processed-output prefix under the sorted dataset path.
    """

    return _join_prefix(
        root,
        "SORTED",
        "BLOCKS",
        block_id,
        capture_date,
        source,
        product_name,
    )


def unsorted_set_prefix(set_name: str, *, root: str = DEFAULT_ROOT) -> str:
    """Return the canonical unsorted source-set prefix.

    Args:
        set_name: Original set identifier or nested set tail used before a block assignment
            exists.
        root: Top-level S3 prefix root, defaulting to ``IHV``.

    Returns:
        The normalized unsorted dataset prefix.
    """

    return _join_prefix(root, "UNSORTED", *_path_tail(set_name))


def dataset_storage_prefix(record: DatasetRecord, *, product_name: str | None = None) -> str:
    """Return the best IHV prefix for a dataset record.

    Args:
        record: Dataset metadata used to decide whether the record is sorted or unsorted.
        product_name: Optional derived product name to route into the processed-output slot.

    Records without an assigned block are routed to the unsorted set area. Derived products use
    the processed-output slot under the sorted dataset source.

    Returns:
        The canonical storage prefix for the dataset record.
    """

    set_name = str(record.data.get("set_name") or record.dataset_id)
    if not record.block_id:
        return unsorted_set_prefix(set_name)
    if product_name:
        return processed_prefix(
            record.block_id,
            record.capture_date,
            record.source,
            product_name,
        )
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
