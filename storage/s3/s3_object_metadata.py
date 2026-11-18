"""Normalize S3 object metadata shared by operational workflows.

Map ingestion, the unsorted-media sorter, and storage reconciliation use these helpers to
compare ETags and exclude repository or Finder placeholder objects consistently.
"""

from __future__ import annotations

from pathlib import PurePosixPath

IGNORED_S3_OBJECT_NAMES = frozenset({".DS_Store", ".gitkeep"})
IGNORED_S3_OBJECT_PREFIXES = ("._",)


def normalize_s3_etag(value: object) -> str:
    """Return a comparable S3 ETag without whitespace or surrounding quotes.

    Args:
        value: ETag value returned by an S3 client, inventory report, or approval record.

    Returns:
        The normalized ETag, or an empty string when no value is available.
    """

    return str(value or "").strip().strip('"')


def is_ignored_s3_object_path(value: object) -> bool:
    """Return whether an object path names Finder or repository placeholder metadata.

    Args:
        value: Full S3 key or relative object path.

    Returns:
        ``True`` for ``.DS_Store``, ``.gitkeep``, or AppleDouble ``._*`` basenames.
    """

    name = PurePosixPath(str(value or "").strip("/")).name
    return name in IGNORED_S3_OBJECT_NAMES or name.startswith(IGNORED_S3_OBJECT_PREFIXES)


def is_scannable_s3_object_key(value: object) -> bool:
    """Return whether a nonempty S3 key represents workflow input.

    Args:
        value: Raw key value from an S3 inventory payload.

    Returns:
        ``True`` when the normalized key is nonempty and is not ignored metadata.
    """

    key = str(value or "").strip("/")
    return bool(key) and not is_ignored_s3_object_path(key)


__all__ = [
    "is_ignored_s3_object_path",
    "is_scannable_s3_object_key",
    "normalize_s3_etag",
]
