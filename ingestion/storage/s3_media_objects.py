"""Define generic S3 object inventory contracts for map ingestion.

Sorted and unsorted ingestion paths share this raw-object adaptation boundary. Source-specific
filtering, grouping, and report construction remain with their respective inventory owners.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping

from storage.s3.s3_object_metadata import normalize_s3_etag as _normalize_s3_etag
from common.values.text_values import optional_str as _optional_str

S3ObjectLister = Callable[[str, str, str | None], list[dict[str, Any]]]


def _relative_key(key: str, root_prefix: str) -> str:
    """Return an object key relative to the configured inventory prefix."""
    normalized_prefix = root_prefix.strip("/")
    if normalized_prefix and key.startswith(f"{normalized_prefix}/"):
        return key[len(normalized_prefix) + 1 :]
    return key


@dataclass(frozen=True)
class S3MediaObject:
    """One normalized S3 object discovered by a media inventory.

    Attributes:
        bucket: Bucket that owns the object.
        key: Full bucket-relative object key.
        relative_path: Object path relative to the inventory root prefix.
        size: Object size in bytes.
        last_modified: Optional source timestamp string.
        etag: Optional normalized ETag without transport quoting.
    """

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
        root_prefix: str,
        payload: Mapping[str, Any],
    ) -> "S3MediaObject":
        """Build a normalized media object from S3 listing metadata.

        Args:
            bucket: Bucket that owns the discovered object.
            root_prefix: Inventory root used to derive the relative path.
            payload: Raw S3 object metadata containing at least ``Key``.

        Returns:
            A normalized object record shared by sorted and unsorted ingestion.
        """
        key = str(payload["Key"]).strip("/")
        return cls(
            bucket=bucket,
            key=key,
            relative_path=_relative_key(key, root_prefix),
            size=int(payload.get("Size") or 0),
            last_modified=_optional_str(payload.get("LastModified")),
            etag=_normalize_s3_etag(payload.get("ETag")) or None,
        )


__all__ = ["S3MediaObject", "S3ObjectLister"]
