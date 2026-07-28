"""Define shared contracts for approved sorted-media mismatch corrections.

The correction planner and AWS executor both use these S3 root, object-identity, and planned
destination contracts. Planning behavior belongs to the focused plan-builder modules, while
network execution belongs to :mod:`map.ingestion.sorted_mismatch_s3`.
"""

from __future__ import annotations

from collections.abc import Callable as _Callable
from dataclasses import dataclass as _dataclass
from typing import Any as _Any


@_dataclass(frozen=True)
class SortedMismatchS3Root:
    """S3 bucket and sorted-media root prefix used for correction planning."""

    bucket: str
    prefix: str


@_dataclass(frozen=True)
class SortedMismatchCorrectionPlan:
    """Planned object-level work for one sorted mismatch correction run."""

    copy_operations: list[dict[str, _Any]]
    source_prefixes: list[dict[str, str]]
    destination_prefixes: list[str]
    kept_source_keys: list[str]
    planned_by_dest_key: dict[str, dict[str, _Any]]
    source_delete_keys: list[str]


ObjectLister = _Callable[[str, SortedMismatchS3Root], list[dict[str, _Any]]]

_NON_BLOCK_SORTED_DESTINATIONS = {"CREEK", "OFFICE"}


def sorted_destination_prefix(
    root: SortedMismatchS3Root,
    destination: str,
    relative_suffix: str,
) -> str:
    """Return the canonical S3 prefix for a reviewed sorted destination.

    Vineyard blocks remain below ``IHV/SORTED/BLOCKS``. The reviewed ``OFFICE`` and ``CREEK``
    collections are siblings of ``BLOCKS`` below ``IHV/SORTED``.
    """

    destination = destination.strip()
    relative_suffix = relative_suffix.strip("/")
    if not destination or not relative_suffix:
        raise ValueError("sorted destination and relative suffix must not be empty")
    destination_upper = destination.upper()
    if destination_upper in _NON_BLOCK_SORTED_DESTINATIONS:
        block_suffix = "/BLOCKS"
        if not root.prefix.endswith(block_suffix):
            raise ValueError(
                "non-block sorted destinations require a root prefix ending in /BLOCKS"
            )
        sorted_root = root.prefix[: -len(block_suffix)]
        return f"{sorted_root}/{destination_upper}/{relative_suffix}/"
    return f"{root.prefix}/{destination}/{relative_suffix}/"


def same_object(left: dict[str, _Any], right: dict[str, _Any]) -> bool:
    """Return whether two S3 object payloads have matching size and ETag."""

    return same_size(left, right) and _clean_etag(left.get("ETag")) == _clean_etag(
        right.get("ETag")
    )


def same_size(left: dict[str, _Any], right: dict[str, _Any]) -> bool:
    """Return whether two S3 object payloads report the same byte size."""

    return int(left.get("Size") or left.get("ContentLength") or 0) == int(
        right.get("Size") or right.get("ContentLength") or 0
    )


def record_planned_destination(
    planned_by_dest_key: dict[str, dict[str, _Any]],
    *,
    source: dict[str, _Any],
    source_key: str,
    destination_key: str,
) -> dict[str, _Any]:
    """Record one planned destination and reject conflicting source-object writes.

    Args:
        planned_by_dest_key: Mutable destination-key index for the current plan.
        source: Source-object metadata returned by the S3 lister.
        source_key: Full key of the source object.
        destination_key: Full key proposed for the destination object.

    Returns:
        The normalized source and destination operation payload.

    Raises:
        RuntimeError: If another non-identical source already targets the destination key.
    """

    existing = planned_by_dest_key.get(destination_key)
    if existing and not same_object(existing["source"], source):
        raise RuntimeError(f"planned destination collision: {destination_key}")
    item = {
        "source": source,
        "source_key": source_key,
        "destination_key": destination_key,
    }
    planned_by_dest_key[destination_key] = item
    return item


def _clean_etag(value: _Any) -> str:
    """Return a comparable ETag string from AWS CLI object payloads."""

    return str(value or "").strip('"')


__all__ = [
    "ObjectLister",
    "SortedMismatchCorrectionPlan",
    "SortedMismatchS3Root",
    "record_planned_destination",
    "same_object",
    "same_size",
    "sorted_destination_prefix",
]
