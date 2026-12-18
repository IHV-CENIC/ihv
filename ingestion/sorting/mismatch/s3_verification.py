"""Verify sorted-mismatch S3 destinations before destructive source cleanup."""

from __future__ import annotations

from typing import Any

import ingestion.sorting.mismatch.s3_transport as s3_transport
from ingestion.sorting.mismatch.contracts import (
    SortedMismatchS3Root,
    same_object as _same_object,
    same_size as _same_size,
)


def destination_objects(
    destination_prefixes: list[str],
    root: SortedMismatchS3Root,
    runtime: s3_transport.SortedMismatchRuntime,
) -> dict[str, dict[str, Any]]:
    """List existing destination objects keyed by S3 key."""

    objects: dict[str, dict[str, Any]] = {}
    for prefix in destination_prefixes:
        for item in s3_transport.list_objects(prefix, root, runtime):
            key = str(item.get("Key") or "")
            if key:
                objects[key] = item
    return objects


def mismatched_after_sync(
    planned_by_dest_key: dict[str, dict[str, Any]],
    destination_prefixes: list[str],
    *,
    root: SortedMismatchS3Root,
    runtime: s3_transport.SortedMismatchRuntime,
) -> list[dict[str, Any]]:
    """Return planned destination writes that remain absent or size-mismatched."""

    existing_destinations = destination_objects(destination_prefixes, root, runtime)
    repairs: list[dict[str, Any]] = []
    for destination_key, item in planned_by_dest_key.items():
        destination = existing_destinations.get(destination_key)
        if destination is None or not _same_size(item["source"], destination):
            repairs.append(item)
    return repairs


def verify_all_destinations(
    planned_by_dest_key: dict[str, dict[str, Any]],
    destination_prefixes: list[str],
    *,
    root: SortedMismatchS3Root,
    runtime: s3_transport.SortedMismatchRuntime,
) -> None:
    """Raise when any planned destination object is missing or size-mismatched."""

    mismatched = mismatched_after_sync(
        planned_by_dest_key,
        destination_prefixes,
        root=root,
        runtime=runtime,
    )
    if mismatched:
        sample = [item["destination_key"] for item in mismatched[:5]]
        raise RuntimeError(
            f"destination verification failed for {len(mismatched)} keys: {sample}"
        )


def verify_key_matches(
    source: dict[str, Any],
    destination_key: str,
    root: SortedMismatchS3Root,
    runtime: s3_transport.SortedMismatchRuntime,
) -> None:
    """Raise when a copied destination key does not match its source object."""

    destination = s3_transport.head_object(destination_key, root, runtime)
    if not _same_object(source, destination):
        raise RuntimeError(f"copy verification failed for {destination_key}")


def verify_text_object(
    destination_key: str,
    content: str,
    *,
    root: SortedMismatchS3Root,
    runtime: s3_transport.SortedMismatchRuntime,
) -> None:
    """Raise when a generated plaintext object differs from its planned UTF-8 bytes.

    The review path reads its lineage markers back in the same way. A size check alone would
    accept a marker with other bytes of the same length.
    """

    actual = s3_transport.get_object_bytes(destination_key, root, runtime)
    if actual != content.encode("utf-8"):
        raise RuntimeError(f"generated-object verification failed for {destination_key}")


__all__ = [
    "destination_objects",
    "mismatched_after_sync",
    "verify_all_destinations",
    "verify_key_matches",
    "verify_text_object",
]
