"""List, filter, and group sorted objects before metadata-report assembly.

This module owns the S3 inventory policy shared by full sorted reports, selected-set
extractor runs, and Dagster fan-out. Report payload construction and per-set cache handling
remain in :mod:`map.ingestion.metadata_report`.
"""

from __future__ import annotations

import heapq
from pathlib import Path
from typing import Protocol

from map.ingestion.grouping_helpers import group_items_by_key as _group_items_by_key
from map.ingestion.metadata_file_contracts import MEDIA_EXTENSIONS as _MEDIA_EXTENSIONS
from map.ingestion.path_helpers import relative_parent_path as _relative_parent
from map.ingestion.s3_media_objects import S3MediaObject as _S3MediaObject
from map.ingestion.s3_media_objects import S3ObjectLister as _S3ObjectLister
from scripts.s3_object_metadata import (
    is_scannable_s3_object_key as _is_scannable_s3_object_key,
)
from scripts.s3_cli import list_s3_objects as _list_s3_objects
from scripts.s3_uri import parse_s3_uri as _parse_s3_uri


class SortedMetadataReportInventoryOptions(Protocol):
    """Report option fields that define sorted-object inventory policy."""

    @property
    def uri(self) -> str: ...

    @property
    def endpoint_url(self) -> str | None: ...

    @property
    def exclude_derivative_outputs(self) -> bool: ...

    @property
    def max_extractor_media_files(self) -> int: ...


def sorted_metadata_report_source(
    config: SortedMetadataReportInventoryOptions,
) -> tuple[str, str]:
    """Return the normalized bucket and prefix for a sorted metadata report.

    Args:
        config: Report options whose ``uri`` identifies the sorted S3 source.

    Returns:
        The source bucket and slash-trimmed sorted prefix.
    """

    bucket, prefix = _parse_s3_uri(config.uri)
    return bucket, prefix.strip("/")


def list_sorted_metadata_objects(
    bucket: str,
    sorted_prefix: str,
    *,
    config: SortedMetadataReportInventoryOptions,
    object_lister: _S3ObjectLister | None,
    list_prefix: str,
) -> list[_S3MediaObject]:
    """List sorted objects and apply the report's extraction inventory policy.

    Args:
        bucket: S3 bucket containing the sorted objects.
        sorted_prefix: Root prefix retained when building relative object paths.
        config: Report options controlling the endpoint and inventory exclusions.
        object_lister: Optional S3 lister override for tests.
        list_prefix: Narrowest S3 prefix that should be listed.

    Returns:
        Scannable objects after derivative exclusion and optional media-file limiting.
        The cap selects unique media keys in lexical order. Returned objects retain
        listing order, including duplicates and non-media entries.
    """

    lister = object_lister or _list_s3_objects
    objects = [
        _S3MediaObject.from_s3_object(
            bucket=bucket,
            root_prefix=sorted_prefix,
            payload=payload,
        )
        for payload in lister(bucket, list_prefix, config.endpoint_url)
        if _is_scannable_s3_object_key(payload.get("Key"))
    ]
    if config.exclude_derivative_outputs:
        objects = [item for item in objects if "/derivatives/" not in f"/{item.key}/"]
    if config.max_extractor_media_files > 0:
        media_keys = {
            item.key
            for item in objects
            if Path(item.relative_path).suffix.lower() in _MEDIA_EXTENSIONS
        }
        allowed_media_keys = set(heapq.nsmallest(config.max_extractor_media_files, media_keys))
        objects = [
            item
            for item in objects
            if item.key not in media_keys or item.key in allowed_media_keys
        ]
    return objects


def discover_sorted_metadata_set_paths(
    objects: list[_S3MediaObject],
) -> list[str]:
    """Return sorted parent paths for independently processable metadata sets.

    Args:
        objects: Listed objects relative to the configured sorted prefix.

    Returns:
        Parent paths in stable lexical order, excluding root-level objects.
    """

    return [
        parent
        for parent, _members in _group_items_by_key(
            objects,
            lambda item: _relative_parent(item.relative_path),
        )
        if parent
    ]


def list_sorted_metadata_set_objects(
    relative_set_path: str,
    *,
    config: SortedMetadataReportInventoryOptions,
    bucket: str,
    sorted_prefix: str,
    object_lister: _S3ObjectLister | None,
) -> tuple[str, list[_S3MediaObject]]:
    """List exactly one sorted metadata set without including nested child sets.

    Args:
        relative_set_path: Set path relative to ``sorted_prefix``.
        config: Report options controlling source access and inventory filtering.
        bucket: S3 bucket containing the sorted objects.
        sorted_prefix: Root sorted prefix used for relative object paths.
        object_lister: Optional S3 lister override for tests.

    Returns:
        The normalized set path and its direct objects.

    Raises:
        ValueError: If ``relative_set_path`` is empty after slash normalization.
    """

    relative_parent_path = relative_set_path.strip("/")
    if not relative_parent_path:
        raise ValueError("relative_set_path must not be empty")
    list_prefix = "/".join((sorted_prefix, relative_parent_path)).strip("/") + "/"
    objects = list_sorted_metadata_objects(
        bucket,
        sorted_prefix,
        config=config,
        object_lister=object_lister,
        list_prefix=list_prefix,
    )
    return (
        relative_parent_path,
        [
            item
            for item in objects
            if _relative_parent(item.relative_path) == relative_parent_path
        ],
    )


__all__ = [
    "SortedMetadataReportInventoryOptions",
    "discover_sorted_metadata_set_paths",
    "list_sorted_metadata_objects",
    "list_sorted_metadata_set_objects",
    "sorted_metadata_report_source",
]
