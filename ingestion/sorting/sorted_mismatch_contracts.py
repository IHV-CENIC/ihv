"""Define shared contracts for approved sorted-media mismatch corrections.

The correction planner and AWS executor both use these S3 root, object-identity, and planned
destination contracts. Planning behavior belongs to the focused plan-builder modules, while
network transport and verification belong to the direct ``sorted_mismatch_s3_*`` owners.
"""

from __future__ import annotations

from ingestion.storage.prefixes import NON_BLOCK_SORTED_DESTINATIONS, sorted_location_prefix

from collections.abc import Callable as _Callable
from dataclasses import dataclass as _dataclass
from dataclasses import field as _field
from typing import Any as _Any

from storage.s3.s3_object_metadata import normalize_s3_etag as _normalize_s3_etag


@_dataclass(frozen=True)
class SortedMismatchS3Root:
    """S3 bucket and sorted-media root prefix used for correction planning."""

    bucket: str
    prefix: str


@_dataclass(frozen=True)
class SortedMismatchCorrectionPlan:
    """Planned object-level work for one sorted mismatch correction run."""

    copy_operations: list[dict[str, _Any]]
    generated_objects: list[dict[str, str]]
    source_prefixes: list[dict[str, str]]
    destination_prefixes: list[str]
    kept_source_keys: list[str]
    planned_by_dest_key: dict[str, dict[str, _Any]]
    source_delete_keys: list[str]


ObjectLister = _Callable[[str, SortedMismatchS3Root], list[dict[str, _Any]]]


@_dataclass
class SortedMismatchPlanningSession:
    """Bind one source namespace and listing capability to plan accumulators.

    Construction stores references and performs no listing or validation. Each
    row compiler uses this session; final execution retains its separate guards.

    Attributes:
        root: Source bucket and sorted-media namespace for this build.
        list_objects: Listing capability invoked only when a row needs inventory.
        source_prefixes: Ordered source summaries and reviewed evidence.
        destination_prefixes: Unique planned destination prefixes.
        planned_by_dest_key: Destination collision index retaining source metadata.
        copy_operations: Ordered object-copy operations.
        generated_objects: Ordered generated text objects.
        source_delete_keys: Planned source deletions, finalized in sorted order.
        kept_source_keys: Sources retained in place, finalized in sorted order.
    """

    root: SortedMismatchS3Root
    list_objects: ObjectLister

    source_prefixes: list[dict[str, str]] = _field(default_factory=list)
    destination_prefixes: set[str] = _field(default_factory=set)
    planned_by_dest_key: dict[str, dict[str, _Any]] = _field(default_factory=dict)
    copy_operations: list[dict[str, _Any]] = _field(default_factory=list)
    generated_objects: list[dict[str, str]] = _field(default_factory=list)
    source_delete_keys: set[str] = _field(default_factory=set)
    kept_source_keys: set[str] = _field(default_factory=set)

    def correction_plan(self) -> SortedMismatchCorrectionPlan:
        """Return a deterministic plan retaining the mutable operation containers."""

        return SortedMismatchCorrectionPlan(
            copy_operations=self.copy_operations,
            generated_objects=self.generated_objects,
            source_prefixes=self.source_prefixes,
            destination_prefixes=sorted(self.destination_prefixes),
            kept_source_keys=sorted(key for key in self.kept_source_keys if key),
            planned_by_dest_key=self.planned_by_dest_key,
            source_delete_keys=sorted(key for key in self.source_delete_keys if key),
        )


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
    if destination.upper() in NON_BLOCK_SORTED_DESTINATIONS and not root.prefix.endswith(
        ("/SORTED", "/BLOCKS")
    ):
        raise ValueError(
            "non-block sorted destinations require a root prefix ending in /BLOCKS"
        )
    return f"{sorted_location_prefix(root.prefix, destination)}{relative_suffix}/"


def same_object(left: dict[str, _Any], right: dict[str, _Any]) -> bool:
    """Return whether two S3 object payloads have matching size and ETag."""

    return same_size(left, right) and _normalize_s3_etag(
        left.get("ETag")
    ) == _normalize_s3_etag(right.get("ETag"))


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


__all__ = [
    "ObjectLister",
    "SortedMismatchCorrectionPlan",
    "SortedMismatchPlanningSession",
    "SortedMismatchS3Root",
    "record_planned_destination",
    "same_object",
    "same_size",
    "sorted_destination_prefix",
]
