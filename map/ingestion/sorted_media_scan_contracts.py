"""Define the sorted-media source default and immutable S3 scan records."""

from __future__ import annotations

from dataclasses import dataclass as _dataclass
from typing import Any as _Any


DEFAULT_SORTED_MEDIA_URI = "s3://ihv-cenic/IHV/SORTED/BLOCKS/"


@_dataclass(frozen=True)
class SortedMediaSet:
    """Describe one parent-prefix group of sorted media objects.

    Attributes:
        bucket: S3 bucket containing the grouped objects.
        set_prefix: Complete key prefix for the grouped set.
        relative_set_path: Set path relative to the sorted-media source root.
        object_count: Number of objects in the set.
        total_size: Combined object size in bytes.
        latest_modified: Newest source modification timestamp, when available.
        sample_keys: Bounded representative object keys.
    """

    bucket: str
    set_prefix: str
    relative_set_path: str
    object_count: int
    total_size: int
    latest_modified: str | None
    sample_keys: tuple[str, ...]

    def to_dict(self) -> dict[str, _Any]:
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


@_dataclass(frozen=True)
class SortedMediaScan:
    """Summarize objects and parent-prefix groups below one sorted S3 source.

    Attributes:
        bucket: S3 bucket that was scanned.
        prefix: Normalized source prefix within the bucket.
        object_count: Number of retained objects.
        total_size: Combined retained object size in bytes.
        set_count: Number of grouped media sets.
        sets: Immutable grouped set summaries.
    """

    bucket: str
    prefix: str
    object_count: int
    total_size: int
    set_count: int
    sets: tuple[SortedMediaSet, ...]

    def to_dict(self, *, set_limit: int | None = None) -> dict[str, _Any]:
        """Return a JSON-serializable scan summary.

        Args:
            set_limit: Optional limit on grouped sets included in the output.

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


__all__ = ["DEFAULT_SORTED_MEDIA_URI", "SortedMediaScan", "SortedMediaSet"]
