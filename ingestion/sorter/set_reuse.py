"""Own previous-report indexing, inventory fingerprints, and guarded set reuse.

Current and previous inventories use the same path index. Reuse policy compares complete
set fingerprints and retains refresh rules for older GPS reports. Returned records are
independent deep copies with the existing report timestamps.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from common.values.numeric_values import int_or_default as _int_or_default
from common.values.time_helpers import utc_now_iso_offset as _utc_now_iso_offset
from ingestion.spatial.block_hit_summaries import UNKNOWN_BLOCK
from ingestion.sorter.gps_sidecar import SIDECAR_POINT_EXTS
from ingestion.sorter.models import MediaSet
from ingestion.sorter.scan_discovery_i360 import i360_lrv_proxy_name
from ingestion.sorter.scan_inventory import normalize_inventory_entry
from ingestion.sorter.set_report_records import GPS_ASSIGNMENT_REPORT_VERSION
from storage.s3.s3_object_metadata import normalize_s3_etag


@dataclass(frozen=True)
class InventoryPathIndex:
    """Index inventory paths that can affect set reuse.

    Attributes:
        entries: Normalized metadata keyed by relative path.
        direct_children: Paths grouped by their immediate parent.
        descendants: All paths beneath each ancestor directory.
    """

    entries: dict[str, dict[str, Any]]
    direct_children: dict[str, set[str]]
    descendants: dict[str, set[str]]


def _normalize_inventory(inventory: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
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

    entries = _normalize_inventory(inventory)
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


def _add_media_sidecars(
    paths: set[str],
    *,
    media_rel: str,
    inventory_index: InventoryPathIndex,
) -> None:
    """Add GPS sidecars and the canonical INSV LRV proxy for one media file.

    Args:
        paths: Mutable relative-path accumulator for the current media set.
        media_rel: Media path relative to the unsorted root.
        inventory_index: Lookup indexes for the current inventory snapshot.
    """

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

    proxy_name = i360_lrv_proxy_name(media_path.name)
    if proxy_name:
        proxy_rel = (media_path.parent / proxy_name).as_posix()
        if proxy_rel in inventory_index.entries:
            paths.add(proxy_rel)


def _relevant_inventory_paths(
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

    paths = set()
    for media_file in media_set.media_files:
        media_rel = _media_file_relative_path(media_file, unsorted_root)
        if media_rel in inventory_index.entries:
            paths.add(media_rel)
        _add_media_sidecars(paths, media_rel=media_rel, inventory_index=inventory_index)
    return sorted(paths)


def _set_inventory_fingerprint(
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

    paths = _relevant_inventory_paths(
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


@dataclass(frozen=True)
class SetReuseIndex:
    """Previous-report state needed to reuse unchanged set records.

    Attributes:
        generated_at: Timestamp from the previous report, used to annotate reused records.
        inventory: Path lookup index built from the previous report inventory.
        records: Previous set records keyed by slash-trimmed set path.
    """

    generated_at: str | None
    inventory: InventoryPathIndex
    records: dict[str, dict[str, Any]]


def build_set_reuse_index(previous_report: dict[str, Any] | None) -> SetReuseIndex:
    """Build a previous-report reuse index.

    Args:
        previous_report: Parsed sorter JSON payload from a prior run.

    Returns:
        Reuse index with normalized inventory lookup and prior set-record candidates.
    """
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


def _inventory_entries_match(current: dict[str, Any], previous: dict[str, Any]) -> bool:
    """Compare inventory entries, tolerating S3-to-local metadata gaps."""

    if current.get("type") != previous.get("type"):
        return False
    if current.get("size") != previous.get("size"):
        return False

    current_etag = normalize_s3_etag(current.get("etag")) or None
    previous_etag = normalize_s3_etag(previous.get("etag")) or None
    if current_etag and previous_etag:
        return current_etag == previous_etag

    if not current_etag and not previous_etag:
        return current.get("modified") == previous.get("modified")

    return True


def _set_inventory_fingerprints_match(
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


def _record_has_unresolved_gps(record: dict[str, Any]) -> bool:
    """Return whether a prior record carried no usable GPS assignment."""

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
    """Return whether a set fingerprint includes a supported GPS sidecar."""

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
    """Return whether a pre-refresh record uses the old outside-polygon routing note."""

    routing_note = str(record.get("routing_note") or "").strip().lower()
    return routing_note == "no known block hits found"


def _needs_sidecar_aware_refresh(
    previous_record: dict[str, Any],
    *,
    current_fingerprint: dict[str, Any] | None,
) -> bool:
    """Return whether an old unresolved GPS record should be reprocessed.

    Older reports predate the sidecar-first GPS path and nearest-block outside-polygon
    display tags. Reusing those records would preserve stale UNKNOWN results even when
    current inventory has GPS sidecar evidence or needs refreshed nearest-block wording.

    Args:
        previous_record: Set record from a previous sorter report.
        current_fingerprint: Current per-set inventory fingerprint, when one exists.

    Returns:
        ``True`` when the previous record should be ignored and the set reprocessed.
    """

    if (
        _int_or_default(previous_record.get("gps_assignment_version"))
        >= GPS_ASSIGNMENT_REPORT_VERSION
    ):
        return False
    if _record_has_stale_outside_polygon_note(previous_record):
        return True
    return _record_has_unresolved_gps(previous_record) and _fingerprint_has_gps_sidecar(
        current_fingerprint
    )


def reusable_set_record(
    media_set: MediaSet,
    *,
    unsorted_root: Path,
    current_inventory: InventoryPathIndex,
    previous: SetReuseIndex,
) -> dict[str, Any] | None:
    """Return a copied prior set record when current inventory is unchanged.

    Args:
        media_set: Current media set being considered for reuse.
        unsorted_root: Root path used to derive stable set-relative keys.
        current_inventory: Inventory path index from the current scan.
        previous: Previous-report reuse index.

    Returns:
        A deep-copied prior set record annotated with reuse timestamps, or ``None`` when the
        set should be freshly processed.
    """
    set_key = media_set_relative_path(media_set, unsorted_root)
    previous_record = previous.records.get(set_key)
    if previous_record is None:
        return None
    if str(previous_record.get("status") or "").lower() == "failed":
        return None

    current_fingerprint = _set_inventory_fingerprint(
        media_set,
        unsorted_root=unsorted_root,
        inventory_index=current_inventory,
    )
    if _needs_sidecar_aware_refresh(
        previous_record,
        current_fingerprint=current_fingerprint,
    ):
        return None
    previous_fingerprint = _set_inventory_fingerprint(
        media_set,
        unsorted_root=unsorted_root,
        inventory_index=previous.inventory,
    )
    if (
        current_fingerprint is None
        or previous_fingerprint is None
        or not _set_inventory_fingerprints_match(
            current_fingerprint,
            previous_fingerprint,
        )
    ):
        return None

    reused_record = copy.deepcopy(previous_record)
    reused_record["reused_from_previous_report"] = True
    reused_record["reused_previous_generated_at"] = previous.generated_at
    reused_record["reused_at"] = _utc_now_iso_offset()
    return reused_record


def count_reused_set_reports(set_reports: list[dict[str, Any]]) -> int:
    """Count report records that were reused from a previous JSON payload.

    Args:
        set_reports: Report records produced for the current run.

    Returns:
        Number of records marked as reused from a previous report.
    """
    return sum(1 for report in set_reports if report.get("reused_from_previous_report"))


__all__ = [
    "InventoryPathIndex",
    "SetReuseIndex",
    "build_inventory_path_index",
    "build_set_reuse_index",
    "count_reused_set_reports",
    "media_set_relative_path",
    "reusable_set_record",
]
