"""Recognize temporary files created by the Nextcloud desktop client.

Nextcloud stages large transfers beside their intended destination using names such as
``video.mp4-chunking-2453901686-4-0``.  These are transport fragments, not media assets.
"""

from __future__ import annotations

from pathlib import PurePosixPath
import re


NEXTCLOUD_CHUNK_NAME_RE = re.compile(
    r"^(?P<original>.+)-chunking-(?P<transfer_id>\d+)-(?P<chunk_count>\d+)-(?P<chunk_index>\d+)$",
    re.IGNORECASE,
)


def nextcloud_temporary_file_parts(path: str) -> dict[str, str | int] | None:
    """Return parsed Nextcloud chunk identity for one path, if present.

    Args:
        path: File name or slash-delimited path to inspect.

    Returns:
        Original file name, transfer identifier, advertised chunk count, and chunk index, or
        ``None`` when the basename is not a Nextcloud temporary chunk.
    """

    match = NEXTCLOUD_CHUNK_NAME_RE.fullmatch(PurePosixPath(path).name)
    if match is None:
        return None
    chunk_count = int(match.group("chunk_count"))
    chunk_index = int(match.group("chunk_index"))
    if chunk_count < 1 or chunk_index >= chunk_count:
        return None
    return {
        "original_name": match.group("original"),
        "transfer_id": match.group("transfer_id"),
        "chunk_count": chunk_count,
        "chunk_index": chunk_index,
    }


def is_nextcloud_temporary_file(path: str) -> bool:
    """Return whether one path uses Nextcloud's large-transfer temporary naming contract."""

    return nextcloud_temporary_file_parts(path) is not None


__all__ = [
    "NEXTCLOUD_CHUNK_NAME_RE",
    "is_nextcloud_temporary_file",
    "nextcloud_temporary_file_parts",
]
