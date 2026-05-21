"""IHV S3 prefix helpers for map ingestion."""

from __future__ import annotations

from map.ingestion.contracts import DatasetRecord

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

    The structure follows `IHV/SORTED/BLOCK/DATE/SOURCE/set/`.
    """

    return _join_prefix(root, "SORTED", block_id, capture_date, source, set_name)


def processed_prefix(
    block_id: str,
    capture_date: str,
    source: str,
    product_name: str,
    *,
    root: str = DEFAULT_ROOT,
) -> str:
    """Return the canonical processed-output prefix for products such as NDVI."""

    return _join_prefix(root, "SORTED", block_id, capture_date, source, product_name)


def unsorted_set_prefix(set_name: str, *, root: str = DEFAULT_ROOT) -> str:
    """Return the canonical unsorted source-set prefix."""

    return _join_prefix(root, "UNSORTED", set_name)


def dataset_storage_prefix(record: DatasetRecord, *, product_name: str | None = None) -> str:
    """Return the best IHV prefix for a dataset record.

    Records without an assigned block are routed to the unsorted set area. Derived products use
    the processed-output slot under the sorted dataset source.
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


def _join_prefix(*parts: str) -> str:
    clean_parts = [_clean_segment(part) for part in parts]
    return "/".join(clean_parts) + "/"


def _clean_segment(value: str) -> str:
    cleaned = str(value).strip().strip("/")
    if not cleaned:
        raise ValueError("S3 prefix segments must not be empty")
    if "/" in cleaned:
        raise ValueError(f"S3 prefix segment contains '/': {value}")
    return cleaned
