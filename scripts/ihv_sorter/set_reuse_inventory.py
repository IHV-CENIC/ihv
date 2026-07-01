"""Inventory fingerprint helpers for sorter set-record reuse."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ihv_sorter.gps_sidecar import SIDECAR_POINT_EXTS
from ihv_sorter.models import MediaSet
from ihv_sorter.scan_inventory import normalize_inventory_entry


@dataclass(frozen=True)
class InventoryPathIndex:
    """Path indexes used to build per-set inventory fingerprints."""

    entries: dict[str, dict[str, Any]]
    direct_children: dict[str, set[str]]
    descendants: dict[str, set[str]]


def normalize_inventory(inventory: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Normalize an inventory mapping from a current or previous report.

    Args:
        inventory: Raw inventory mapping from a report payload.

    Returns:
        Normalized inventory records keyed by slash-trimmed relative path.
    """

    if not isinstance(inventory, dict):
        return {}
    return {
        path.strip("/"): normalize_inventory_entry(entry)
        for path, entry in inventory.items()
        if isinstance(path, str) and isinstance(entry, dict) and path.strip("/")
    }


def build_inventory_path_index(inventory: dict[str, Any] | None) -> InventoryPathIndex:
    """Build direct-child and descendant indexes for inventory path lookup.

    Args:
        inventory: Raw or normalized inventory mapping.

    Returns:
        Indexes used to find inventory records relevant to each media set.
    """

    entries = normalize_inventory(inventory)
    direct_children: dict[str, set[str]] = {}
    descendants: dict[str, set[str]] = {}

    for rel_path in entries:
        parent = str(Path(rel_path).parent)
        if parent == ".":
            parent = ""
        direct_children.setdefault(parent, set()).add(rel_path)

        parts = Path(rel_path).parts
        for depth in range(len(parts)):
            ancestor = Path(*parts[:depth]).as_posix() if depth else ""
            descendants.setdefault(ancestor, set()).add(rel_path)

    return InventoryPathIndex(
        entries=entries,
        direct_children=direct_children,
        descendants=descendants,
    )


def media_set_relative_path(media_set: MediaSet, unsorted_root: Path) -> str:
    """Return the stable relative set path used as the report record key.

    Args:
        media_set: Media set discovered by the sorter.
        unsorted_root: Root directory for unsorted media.

    Returns:
        The slash-trimmed set path relative to ``unsorted_root``.
    """

    return media_set.set_path.relative_to(unsorted_root).as_posix().strip("/")


def _media_file_relative_path(media_file: Path, unsorted_root: Path) -> str:
    """Return one media file path relative to the unsorted root."""

    return media_file.relative_to(unsorted_root).as_posix().strip("/")


def _insv_proxy_rel_path(media_rel: str) -> str | None:
    """Return the relative LRV proxy path for an INSV file when the name matches."""

    media_path = Path(media_rel)
    if media_path.suffix.lower() != ".insv":
        return None
    stem = media_path.stem
    if not stem.startswith("VID_"):
        return None
    lrv_stem = "LRV_" + stem[4:].replace("_00_", "_01_", 1)
    return (media_path.parent / f"{lrv_stem}.lrv").as_posix()


def _add_media_sidecars(
    paths: set[str],
    *,
    media_rel: str,
    inventory_index: InventoryPathIndex,
) -> None:
    """Add per-file GPS sidecars and INSV LRV proxy files for one media path."""

    media_path = Path(media_rel)
    parent = str(media_path.parent)
    if parent == ".":
        parent = ""
    siblings = inventory_index.direct_children.get(parent, set())
    for sibling in siblings:
        sibling_path = Path(sibling)
        if sibling_path.stem != media_path.stem:
            continue
        if sibling_path.suffix.lower() in SIDECAR_POINT_EXTS:
            paths.add(sibling)

    proxy_rel = _insv_proxy_rel_path(media_rel)
    if proxy_rel is not None and proxy_rel in inventory_index.entries:
        paths.add(proxy_rel)


def relevant_inventory_paths(
    media_set: MediaSet,
    *,
    unsorted_root: Path,
    inventory_index: InventoryPathIndex,
) -> list[str]:
    """Return inventory paths that can affect one set's report output.

    Folder sets use the whole folder subtree. File-based sets use explicit media files plus
    matching GPS sidecars and INSV LRV proxies.

    Args:
        media_set: Media set to fingerprint.
        unsorted_root: Root directory for unsorted media.
        inventory_index: Inventory lookup indexes for the current or previous report.

    Returns:
        Sorted relative inventory paths that contribute to the set output.
    """

    set_rel = media_set_relative_path(media_set, unsorted_root)

    if media_set.mode == "folder-set":
        paths = set(inventory_index.descendants.get(set_rel, set()))
        if set_rel in inventory_index.entries:
            paths.add(set_rel)
        return sorted(paths)

    paths: set[str] = set()
    for media_file in media_set.media_files:
        media_rel = _media_file_relative_path(media_file, unsorted_root)
        if media_rel in inventory_index.entries:
            paths.add(media_rel)
        _add_media_sidecars(paths, media_rel=media_rel, inventory_index=inventory_index)
    return sorted(paths)


def set_inventory_fingerprint(
    media_set: MediaSet,
    *,
    unsorted_root: Path,
    inventory_index: InventoryPathIndex,
) -> dict[str, Any] | None:
    """Build a comparable inventory fingerprint for one media set.

    Args:
        media_set: Media set to fingerprint.
        unsorted_root: Root directory for unsorted media.
        inventory_index: Inventory lookup indexes for the current or previous report.

    Returns:
        A comparable fingerprint payload, or ``None`` when no relevant paths exist.
    """

    paths = relevant_inventory_paths(
        media_set,
        unsorted_root=unsorted_root,
        inventory_index=inventory_index,
    )
    if not paths:
        return None
    media_files = [
        _media_file_relative_path(media_file, unsorted_root)
        for media_file in media_set.media_files
    ]
    return {
        "source": media_set.source,
        "mode": media_set.mode,
        "media_files": media_files,
        "entries": [
            {
                "path": path,
                "type": inventory_index.entries[path].get("type"),
                "size": inventory_index.entries[path].get("size"),
                "modified": inventory_index.entries[path].get("modified"),
                "etag": inventory_index.entries[path].get("etag"),
                "signature": inventory_index.entries[path]["signature"],
            }
            for path in paths
            if path in inventory_index.entries
        ],
    }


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


__all__ = [
    "InventoryPathIndex",
    "build_inventory_path_index",
    "media_set_relative_path",
    "normalize_inventory",
    "relevant_inventory_paths",
    "set_inventory_fingerprint",
    "set_inventory_fingerprints_match",
]
