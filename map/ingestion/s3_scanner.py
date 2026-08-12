"""Execute sorted-media S3 inventory filtering, grouping, and scan construction.

Source defaults and immutable result records live in
:mod:`map.ingestion.sorted_media_scan_contracts` so contract-only consumers avoid this
transport owner.
"""

from __future__ import annotations

from typing import Iterable as _Iterable

from map.ingestion.grouping_helpers import (
    group_items_by_key as _group_items_by_key,
    latest_timestamp as _latest_timestamp,
)
from map.ingestion.path_helpers import relative_parent_path as _relative_parent_path
from map.ingestion.s3_media_objects import S3MediaObject as _S3MediaObject
from map.ingestion.s3_media_objects import S3ObjectLister as _S3ObjectLister
from map.ingestion.sorted_media_scan_contracts import (
    DEFAULT_SORTED_MEDIA_URI as _DEFAULT_SORTED_MEDIA_URI,
    SortedMediaScan as _SortedMediaScan,
    SortedMediaSet as _SortedMediaSet,
)
import scripts.s3_cli as _s3_cli
from scripts.s3_object_metadata import (
    is_scannable_s3_object_key as _is_scannable_s3_object_key,
)
from scripts.s3_uri import parse_s3_uri as _parse_s3_uri

_DEFAULT_SAMPLE_LIMIT = 5


def scan_sorted_media(
    uri: str = _DEFAULT_SORTED_MEDIA_URI,
    *,
    endpoint_url: str | None = None,
    object_lister: _S3ObjectLister | None = None,
    sample_limit: int = _DEFAULT_SAMPLE_LIMIT,
) -> _SortedMediaScan:
    """Scan sorted media objects and group them by parent S3 prefix.

    Args:
        uri: Root sorted-media S3 URI to scan.
        endpoint_url: Optional S3 endpoint override.
        object_lister: Injectable object-listing callback for tests.
        sample_limit: Number of sample keys to retain per grouped set.

    The first scanner pass deliberately stops at object inventory and parent-prefix grouping.
    The next ingestion step will parse those groups into map dataset records.

    Returns:
        A summarized scan result containing discovered objects and grouped parent prefixes.
    """

    bucket, prefix = _parse_s3_uri(uri)
    sorted_prefix = prefix.strip("/")
    lister = object_lister or _s3_cli.list_s3_objects
    objects = [
        _S3MediaObject.from_s3_object(
            bucket=bucket,
            root_prefix=sorted_prefix,
            payload=payload,
        )
        for payload in lister(bucket, sorted_prefix, endpoint_url)
        if _is_scannable_s3_object_key(payload.get("Key"))
    ]
    sets = _group_objects(bucket, sorted_prefix, objects, sample_limit=sample_limit)
    return _SortedMediaScan(
        bucket=bucket,
        prefix=sorted_prefix,
        object_count=len(objects),
        total_size=sum(item.size for item in objects),
        set_count=len(sets),
        sets=tuple(sets),
    )


def _group_objects(
    bucket: str,
    sorted_prefix: str,
    objects: _Iterable[_S3MediaObject],
    *,
    sample_limit: int,
) -> list[_SortedMediaSet]:
    """Group sorted-media objects by parent prefix and build aggregate summaries.

    Args:
        bucket: Bucket that owns the scanned objects.
        sorted_prefix: Root sorted-media prefix used for set-prefix reconstruction.
        objects: Normalized sorted-media objects to group.
        sample_limit: Number of sample keys to retain per grouped set.

    Returns:
        Aggregated set summaries sorted by relative parent path.
    """

    sets = []
    for relative_parent, members in _group_items_by_key(objects, _relative_parent_group_key):
        members.sort(key=lambda item: item.key)
        latest_modified = _latest_timestamp(members, lambda item: item.last_modified)
        set_prefix = "/".join(
            part for part in (sorted_prefix, relative_parent.strip("/")) if part
        )
        sets.append(
            _SortedMediaSet(
                bucket=bucket,
                set_prefix=set_prefix,
                relative_set_path=relative_parent,
                object_count=len(members),
                total_size=sum(item.size for item in members),
                latest_modified=latest_modified,
                sample_keys=tuple(item.key for item in members[:sample_limit]),
            )
        )
    return sets


def _relative_parent_group_key(item: _S3MediaObject) -> str:
    """Return the normalized parent-path grouping key for one sorted media object."""

    return _relative_parent_path(item.relative_path)


__all__ = ["scan_sorted_media"]
