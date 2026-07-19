"""Shared builders for local sorted-storage alignment tests."""

from __future__ import annotations

from storage.scripts.align_local_sorted_to_s3_inventory import ObjectEntry


def object_entry(relative_path: str, size: int = 10) -> ObjectEntry:
    """Build a local or S3 object entry for alignment tests."""

    return ObjectEntry(relative_path, size)
