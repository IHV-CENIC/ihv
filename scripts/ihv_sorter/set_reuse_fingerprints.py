"""Fingerprint comparison helpers for unchanged sorter set reuse."""

from __future__ import annotations

from typing import Any


def _entry_etag(entry: dict[str, Any]) -> str | None:
    """Return a normalized ETag value when one is available."""

    value = entry.get("etag")
    if value is None:
        return None
    text = str(value).strip().strip('"')
    return text or None


def _inventory_entries_match(current: dict[str, Any], previous: dict[str, Any]) -> bool:
    """Compare inventory entries, tolerating S3-to-local metadata gaps."""

    if current.get("type") != previous.get("type"):
        return False
    if current.get("size") != previous.get("size"):
        return False

    current_etag = _entry_etag(current)
    previous_etag = _entry_etag(previous)
    if current_etag and previous_etag:
        return current_etag == previous_etag

    if not current_etag and not previous_etag:
        return current.get("modified") == previous.get("modified")

    return True


def set_inventory_fingerprints_match(
    current: dict[str, Any],
    previous: dict[str, Any],
) -> bool:
    """Return whether two per-set inventory fingerprints are reuse-compatible.

    Args:
        current: Fingerprint built from the current inventory.
        previous: Fingerprint built from the previous report inventory.

    Returns:
        ``True`` when the media-set identity and all relevant entries still match.
    """

    for key in ("source", "mode", "media_files"):
        if current.get(key) != previous.get(key):
            return False

    current_entries = {
        str(entry.get("path") or ""): entry
        for entry in current.get("entries") or []
        if isinstance(entry, dict) and entry.get("path")
    }
    previous_entries = {
        str(entry.get("path") or ""): entry
        for entry in previous.get("entries") or []
        if isinstance(entry, dict) and entry.get("path")
    }
    if set(current_entries) != set(previous_entries):
        return False

    return all(
        _inventory_entries_match(current_entries[path], previous_entries[path])
        for path in current_entries
    )


__all__ = ["set_inventory_fingerprints_match"]
