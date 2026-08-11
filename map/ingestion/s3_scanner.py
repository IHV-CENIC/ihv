"""S3 scanner for sorted map media assets."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from map.ingestion.grouping_helpers import (
    group_items_by_key as _group_items_by_key,
    latest_timestamp as _latest_timestamp,
)
from map.ingestion.value_helpers import optional_str as _optional_str
import scripts.s3_cli as _s3_cli
from scripts.s3_object_metadata import (
    is_scannable_s3_object_key as _is_scannable_s3_object_key,
)
from scripts.s3_object_metadata import normalize_s3_etag as _normalize_s3_etag
from scripts.s3_uri import parse_s3_uri as _parse_s3_uri

DEFAULT_SORTED_MEDIA_URI = "s3://ihv-cenic/IHV/SORTED/BLOCKS/"
DEFAULT_SAMPLE_LIMIT = 5

ObjectLister = Callable[[str, str, str | None], list[dict[str, Any]]]


def _relative_key(key: str, prefix: str) -> str:
    """Return an object key relative to the configured sorted-media prefix."""
    normalized_prefix = prefix.strip("/")
    if normalized_prefix and key.startswith(f"{normalized_prefix}/"):
        return key[len(normalized_prefix) + 1 :]
    return key


@dataclass(frozen=True)
class SortedMediaObject:
    """One S3 object discovered under the sorted-media prefix."""

    bucket: str
    key: str
    relative_path: str
    size: int
    last_modified: str | None
    etag: str | None

    @classmethod
    def from_s3_object(
        cls,
        *,
        bucket: str,
        sorted_prefix: str,
        payload: Mapping[str, Any],
    ) -> "SortedMediaObject":
        """Build a normalized object record from AWS CLI object metadata.

        Args:
            bucket: Bucket that owns the discovered object.
            sorted_prefix: Root sorted-media prefix used to derive relative paths.
            payload: Raw AWS CLI object metadata dictionary.

        Returns:
            A normalized ``SortedMediaObject`` instance.
        """

        key = str(payload["Key"]).strip("/")
        return cls(
            bucket=bucket,
            key=key,
            relative_path=_relative_key(key, sorted_prefix),
            size=int(payload.get("Size") or 0),
            last_modified=_optional_str(payload.get("LastModified")),
            etag=_normalize_s3_etag(payload.get("ETag")) or None,
        )


@dataclass(frozen=True)
class SortedMediaSet:
    """A parent-prefix group of sorted media objects."""

    bucket: str
    set_prefix: str
    relative_set_path: str
    object_count: int
    total_size: int
    latest_modified: str | None
    sample_keys: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable set summary.

        Returns:
            A dictionary form suitable for JSON output or downstream reporting.
        """

        return {
            "bucket": self.bucket,
            "set_prefix": self.set_prefix,
            "relative_set_path": self.relative_set_path,
            "object_count": self.object_count,
            "total_size": self.total_size,
            "latest_modified": self.latest_modified,
            "sample_keys": list(self.sample_keys),
        }


@dataclass(frozen=True)
class SortedMediaScan:
    """Summary of objects and parent-prefix groups under a sorted-media S3 prefix."""

    bucket: str
    prefix: str
    object_count: int
    total_size: int
    set_count: int
    sets: tuple[SortedMediaSet, ...]

    def to_dict(self, *, set_limit: int | None = None) -> dict[str, Any]:
        """Return a JSON-serializable scan summary.

        Args:
            set_limit: Optional limit on how many grouped sets to include in the output.

        Returns:
            A dictionary form suitable for JSON output or downstream reporting.
        """

        sets = self.sets[:set_limit] if set_limit is not None else self.sets
        return {
            "bucket": self.bucket,
            "prefix": self.prefix,
            "object_count": self.object_count,
            "total_size": self.total_size,
            "set_count": self.set_count,
            "returned_set_count": len(sets),
            "sets": [item.to_dict() for item in sets],
        }


def scan_sorted_media(
    uri: str = DEFAULT_SORTED_MEDIA_URI,
    *,
    endpoint_url: str | None = None,
    object_lister: ObjectLister | None = None,
    sample_limit: int = DEFAULT_SAMPLE_LIMIT,
) -> SortedMediaScan:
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
        SortedMediaObject.from_s3_object(
            bucket=bucket,
            sorted_prefix=sorted_prefix,
            payload=payload,
        )
        for payload in lister(bucket, sorted_prefix, endpoint_url)
        if _is_scannable_s3_object_key(payload.get("Key"))
    ]
    sets = _group_objects(bucket, sorted_prefix, objects, sample_limit=sample_limit)
    return SortedMediaScan(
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
    objects: Iterable[SortedMediaObject],
    *,
    sample_limit: int,
) -> list[SortedMediaSet]:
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
            SortedMediaSet(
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


def _relative_parent_group_key(item: SortedMediaObject) -> str:
    """Return the normalized parent-path grouping key for one sorted media object."""

    relative_parent = str(Path(item.relative_path).parent)
    return "" if relative_parent == "." else relative_parent


__all__ = [
    "DEFAULT_SORTED_MEDIA_URI",
    "ObjectLister",
    "SortedMediaObject",
    "SortedMediaScan",
    "SortedMediaSet",
    "scan_sorted_media",
]
