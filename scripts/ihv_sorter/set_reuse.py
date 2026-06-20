"""Reuse unchanged set reports from a previous sorter JSON payload."""

from __future__ import annotations

import copy
import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ihv_sorter.kml_blocks import UNKNOWN_BLOCK
from ihv_sorter.gps_sidecar import SIDECAR_POINT_EXTS
from ihv_sorter.models import MediaSet
from ihv_sorter.scan_inventory import normalize_inventory_entry
from ihv_sorter.set_report_records import GPS_ASSIGNMENT_REPORT_VERSION


@dataclass(frozen=True)
class InventoryPathIndex:
    """Path indexes used to build per-set inventory fingerprints."""

    entries: dict[str, dict[str, Any]]
    direct_children: dict[str, set[str]]
    descendants: dict[str, set[str]]


@dataclass(frozen=True)
class SetReuseIndex:
    """Previous-report state needed to reuse unchanged set records."""

    generated_at: str | None
    inventory: InventoryPathIndex
    records: dict[str, dict[str, Any]]


def normalize_inventory(inventory: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Normalize an inventory mapping from a current or previous report."""
    if not isinstance(inventory, dict):
        return {}
    return {
        path.strip("/"): normalize_inventory_entry(entry)
        for path, entry in inventory.items()
        if isinstance(path, str) and isinstance(entry, dict) and path.strip("/")
    }


def build_inventory_path_index(inventory: dict[str, Any] | None) -> InventoryPathIndex:
    """Build direct-child and descendant indexes for inventory path lookup."""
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
    """Return the stable relative set path used as the report record key."""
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
    """Return inventory paths that can affect one set's report output."""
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
    """Build a comparable inventory fingerprint for one media set."""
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
    """Return whether two per-set inventory fingerprints are reuse-compatible."""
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


def _record_gps_assignment_version(record: dict[str, Any]) -> int:
    """Return the GPS assignment version marker on a prior set record."""
    try:
        return int(record.get("gps_assignment_version") or 0)
    except (TypeError, ValueError):
        return 0


def _record_has_unresolved_gps(record: dict[str, Any]) -> bool:
    """Return True when a prior record carried no usable GPS assignment."""
    primary_block = str(record.get("primary_block") or "").upper()
    assigned_blocks = str(record.get("assigned_blocks") or "").upper()
    routing_note = str(record.get("routing_note") or "").lower()
    assignment_stats = record.get("assignment_stats") or {}
    unknown_assignments = assignment_stats.get("unknown_assignments")
    direct_assignments = assignment_stats.get("direct_assignments")
    all_assignments_unknown = (
        isinstance(unknown_assignments, int)
        and isinstance(direct_assignments, int)
        and direct_assignments > 0
        and unknown_assignments >= direct_assignments
    )
    return (
        primary_block == UNKNOWN_BLOCK
        or assigned_blocks == UNKNOWN_BLOCK
        or "no gps" in routing_note
        or all_assignments_unknown
    )


def _fingerprint_has_gps_sidecar(fingerprint: dict[str, Any] | None) -> bool:
    """Return True when a set fingerprint includes a supported GPS sidecar."""
    if not fingerprint:
        return False
    for entry in fingerprint.get("entries") or []:
        if not isinstance(entry, dict):
            continue
        path = str(entry.get("path") or "")
        if Path(path).suffix.lower() in SIDECAR_POINT_EXTS:
            return True
    return False


def _record_has_stale_outside_polygon_note(record: dict[str, Any]) -> bool:
    """Return True for pre-refresh records using the outside-polygon routing note."""
    routing_note = str(record.get("routing_note") or "").strip().lower()
    return routing_note == "no known block hits found"


def _needs_sidecar_aware_refresh(
    previous_record: dict[str, Any],
    *,
    current_fingerprint: dict[str, Any] | None,
) -> bool:
    """Return True when an old unresolved GPS record should be reprocessed.

    Older reports predate the sidecar-first GPS path.  Reusing their UNKNOWN
    results would preserve stale failures even when a matching SRT/CSV/GPX
    sidecar is present in the current inventory.
    """
    if _record_gps_assignment_version(previous_record) >= GPS_ASSIGNMENT_REPORT_VERSION:
        return False
    if _record_has_stale_outside_polygon_note(previous_record):
        return True
    return _record_has_unresolved_gps(previous_record) and _fingerprint_has_gps_sidecar(
        current_fingerprint
    )


def build_set_reuse_index(previous_report: dict[str, Any] | None) -> SetReuseIndex:
    """Build a previous-report reuse index."""
    if not isinstance(previous_report, dict):
        return SetReuseIndex(
            generated_at=None,
            inventory=build_inventory_path_index({}),
            records={},
        )

    records: dict[str, dict[str, Any]] = {}
    for raw_record in previous_report.get("sets") or []:
        if not isinstance(raw_record, dict):
            continue
        set_key = str(raw_record.get("set") or "").strip("/")
        if set_key:
            records[set_key] = raw_record

    return SetReuseIndex(
        generated_at=str(previous_report.get("generated_at") or "") or None,
        inventory=build_inventory_path_index(previous_report.get("inventory")),
        records=records,
    )


def reusable_set_record(
    media_set: MediaSet,
    *,
    unsorted_root: Path,
    current_inventory: InventoryPathIndex,
    previous: SetReuseIndex,
) -> dict[str, Any] | None:
    """Return a copied prior set record when current inventory is unchanged."""
    set_key = media_set_relative_path(media_set, unsorted_root)
    previous_record = previous.records.get(set_key)
    if previous_record is None:
        return None
    if str(previous_record.get("status") or "").lower() == "failed":
        return None

    current_fingerprint = set_inventory_fingerprint(
        media_set,
        unsorted_root=unsorted_root,
        inventory_index=current_inventory,
    )
    if _needs_sidecar_aware_refresh(
        previous_record,
        current_fingerprint=current_fingerprint,
    ):
        return None
    previous_fingerprint = set_inventory_fingerprint(
        media_set,
        unsorted_root=unsorted_root,
        inventory_index=previous.inventory,
    )
    if (
        current_fingerprint is None
        or previous_fingerprint is None
        or not set_inventory_fingerprints_match(current_fingerprint, previous_fingerprint)
    ):
        return None

    reused_record = copy.deepcopy(previous_record)
    reused_record["reused_from_previous_report"] = True
    reused_record["reused_previous_generated_at"] = previous.generated_at
    reused_record["reused_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    return reused_record


def count_reused_set_reports(set_reports: list[dict[str, Any]]) -> int:
    """Count report records that were reused from a previous JSON payload."""
    return sum(1 for report in set_reports if report.get("reused_from_previous_report"))


__all__ = [
    "InventoryPathIndex",
    "SetReuseIndex",
    "build_inventory_path_index",
    "build_set_reuse_index",
    "count_reused_set_reports",
    "media_set_relative_path",
    "relevant_inventory_paths",
    "reusable_set_record",
    "set_inventory_fingerprint",
    "set_inventory_fingerprints_match",
]
