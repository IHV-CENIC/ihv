"""List and group unsorted intake objects before report assembly."""

from __future__ import annotations

from pathlib import Path

from ingestion.sorting.processed_unsorted_sources import (
    filter_unprocessed_objects,
    load_processed_source_index,
)
from ingestion.storage.s3_media_objects import S3MediaObject, S3ObjectLister
from ingestion.intake.unsorted_intake_grouping import group_path as unsorted_group_path
from ingestion.intake.unsorted_intake_sets import is_intake_object


def listed_unsorted_objects(
    bucket: str,
    list_prefix: str,
    *,
    endpoint_url: str | None,
    processed_copy_report_path: str | None,
    lister: S3ObjectLister,
    sorted_prefix: str | None = None,
) -> list[S3MediaObject]:
    """List scannable S3 objects under an unsorted prefix.

    Args:
        bucket: S3 bucket that contains the unsorted intake prefix.
        list_prefix: Prefix to pass to the object lister.
        endpoint_url: Optional S3-compatible endpoint URL.
        processed_copy_report_path: Optional sorting copy/move report used to suppress already
            processed unsorted source objects.
        lister: Object listing callable.
        sorted_prefix: Optional prefix root used when converting listed keys to relative paths.
            Per-set listing uses this to list a narrower parent prefix while preserving
            unsorted-prefix-relative paths.

    Returns:
        Scannable, unprocessed sorted-media object records in lister order.
    """

    relative_root = (sorted_prefix or list_prefix).strip("/")
    objects = [
        S3MediaObject.from_s3_object(
            bucket=bucket,
            root_prefix=relative_root,
            payload=payload,
        )
        for payload in lister(bucket, list_prefix.strip("/"), endpoint_url)
        if is_intake_object(payload)
    ]
    # Manual backlog and camera support files are outside automatic intake.
    objects = [
        item
        for item in objects
        if not item.relative_path.startswith(("NO_GPS/", "M3M/MISC/", "I360/9 Jun data/MISC/"))
    ]
    processed_sources = load_processed_source_index(processed_copy_report_path)
    return filter_unprocessed_objects(objects, processed_sources)


def discovered_unsorted_set_paths(
    objects: list[S3MediaObject],
    *,
    max_sets: int | None = None,
) -> list[str]:
    """Return grouped unsorted-media set paths from listed objects.

    Args:
        objects: Listed, unprocessed unsorted intake objects.
        max_sets: Optional cap for bounded dry-run discovery.

    Returns:
        Sorted grouped set paths relative to the unsorted prefix.
    """

    set_paths = sorted({unsorted_group_path(item.relative_path) for item in objects})
    if max_sets is not None:
        return set_paths[:max_sets]
    return set_paths


def set_listing_prefix(unsorted_prefix: str, relative_set_path: str) -> str:
    """Return the narrowest safe S3 prefix to list for one grouped set.

    Args:
        unsorted_prefix: Root unsorted prefix without the S3 bucket.
        relative_set_path: Grouped set path relative to ``unsorted_prefix``.

    Returns:
        Parent listing prefix that can contain the requested set's files. The return value is
        still rooted under ``unsorted_prefix`` so object relative paths remain stable.
    """

    set_path = relative_set_path.strip("/")
    if set_path.lower() == "m3m" or set_path.lower().startswith("m3m/"):
        return "/".join(part for part in (unsorted_prefix.strip("/"), set_path) if part) + "/"
    parent = Path(set_path).parent
    if str(parent) == ".":
        return unsorted_prefix.strip("/")
    return "/".join(part for part in (unsorted_prefix.strip("/"), str(parent)) if part)


__all__ = [
    "discovered_unsorted_set_paths",
    "listed_unsorted_objects",
    "set_listing_prefix",
]
