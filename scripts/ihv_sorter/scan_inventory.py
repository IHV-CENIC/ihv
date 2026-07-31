"""Inventory snapshot builders for the unsorted-media sorter.

The helpers in this module normalize persisted inventory records and build inventories from
local and S3 media trees. Report-facing summaries, tree payloads, previous-report loading, and
scan diffs live in ``scan_inventory_reports``.
"""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
from typing import Any

from scripts.ihv_sorter.models import S3Context
from scripts.s3_object_metadata import normalize_s3_etag


def inventory_entry_signature(entry: dict[str, Any]) -> str:
    """Build a stable signature for one inventory entry.

    Args:
        entry: Inventory entry to summarize.

    Returns:
        A colon-delimited signature covering the entry type, size, modified time, and ETag.
    """
    parts = [str(entry.get("type") or "")]
    for key in ("size", "modified", "etag"):
        value = entry.get(key)
        parts.append("" if value is None else str(value))
    return ":".join(parts)


def normalize_inventory_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """Normalize one raw inventory entry into the persisted schema.

    Args:
        entry: Raw inventory mapping.

    Returns:
        A normalized inventory record with a derived signature.
    """
    normalized = {
        "path": str(entry.get("path") or "").strip("/"),
        "type": str(entry.get("type") or ""),
        "size": entry.get("size"),
        "modified": entry.get("modified"),
        "etag": entry.get("etag"),
    }
    normalized["signature"] = inventory_entry_signature(normalized)
    return normalized


def _iso_utc_from_mtime(mtime_seconds: float) -> str:
    """Convert a filesystem modification time to an ISO-8601 UTC timestamp.

    Args:
        mtime_seconds: POSIX modification time in seconds since the epoch.

    Returns:
        The corresponding timezone-aware UTC timestamp.
    """

    return dt.datetime.fromtimestamp(mtime_seconds, tz=dt.timezone.utc).isoformat()


def build_local_inventory(unsorted_root: Path) -> dict[str, dict[str, Any]]:
    """Build an inventory snapshot from a local directory tree.

    Args:
        unsorted_root: Root directory to scan.
    Returns:
        A mapping of relative paths to normalized inventory records.
    """
    inventory: dict[str, dict[str, Any]] = {}

    for dirpath, dirnames, filenames in os.walk(unsorted_root):
        current_dir = Path(dirpath)
        if current_dir != unsorted_root:
            rel_dir = current_dir.relative_to(unsorted_root).as_posix()
        else:
            rel_dir = ""
        if rel_dir:
            dir_stat = current_dir.stat()
            inventory[rel_dir] = normalize_inventory_entry(
                {
                    "path": rel_dir,
                    "type": "directory",
                    "size": None,
                    "modified": _iso_utc_from_mtime(dir_stat.st_mtime),
                    "etag": None,
                }
            )

        dirnames.sort()
        filenames.sort()
        for file_name in filenames:
            file_path = current_dir / file_name
            file_stat = file_path.stat()
            rel_file = file_path.relative_to(unsorted_root).as_posix()
            inventory[rel_file] = normalize_inventory_entry(
                {
                    "path": rel_file,
                    "type": "file",
                    "size": file_stat.st_size,
                    "modified": _iso_utc_from_mtime(file_stat.st_mtime),
                    "etag": None,
                }
            )

    return inventory


def build_s3_inventory(s3ctx: S3Context) -> dict[str, dict[str, Any]]:
    """Build an inventory snapshot from an S3-backed media context.

    Args:
        s3ctx: S3 discovery context.

    Returns:
        A mapping of relative paths to normalized inventory records.
    """
    inventory: dict[str, dict[str, Any]] = {}
    directories: set[str] = set()
    prefix_with_slash = f"{s3ctx.prefix}/" if s3ctx.prefix else ""

    for key in s3ctx.keys:
        if prefix_with_slash and key.startswith(prefix_with_slash):
            rel = key[len(prefix_with_slash) :]
        else:
            rel = key
        rel = rel.strip("/")
        if not rel:
            continue

        parts = Path(rel).parts
        for depth in range(1, len(parts)):
            directories.add(Path(*parts[:depth]).as_posix())

        obj = s3ctx.object_map.get(key, {})
        etag = normalize_s3_etag(obj.get("ETag")) or None
        inventory[rel] = normalize_inventory_entry(
            {
                "path": rel,
                "type": "file",
                "size": int(obj.get("Size") or 0),
                "modified": str(obj.get("LastModified") or "") or None,
                "etag": etag,
            }
        )

    for directory in sorted(directories):
        inventory[directory] = normalize_inventory_entry(
            {
                "path": directory,
                "type": "directory",
                "size": None,
                "modified": None,
                "etag": None,
            }
        )

    return inventory
