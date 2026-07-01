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
from ihv_sorter.set_report_records import GPS_ASSIGNMENT_REPORT_VERSION
from ihv_sorter import set_reuse_inventory as reuse_inventory


@dataclass(frozen=True)
class SetReuseIndex:
    """Previous-report state needed to reuse unchanged set records."""

    generated_at: str | None
    inventory: reuse_inventory.InventoryPathIndex
    records: dict[str, dict[str, Any]]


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
            inventory=reuse_inventory.build_inventory_path_index({}),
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
        inventory=reuse_inventory.build_inventory_path_index(previous_report.get("inventory")),
        records=records,
    )


def reusable_set_record(
    media_set: MediaSet,
    *,
    unsorted_root: Path,
    current_inventory: reuse_inventory.InventoryPathIndex,
    previous: SetReuseIndex,
) -> dict[str, Any] | None:
    """Return a copied prior set record when current inventory is unchanged."""
    set_key = reuse_inventory.media_set_relative_path(media_set, unsorted_root)
    previous_record = previous.records.get(set_key)
    if previous_record is None:
        return None
    if str(previous_record.get("status") or "").lower() == "failed":
        return None

    current_fingerprint = reuse_inventory.set_inventory_fingerprint(
        media_set,
        unsorted_root=unsorted_root,
        inventory_index=current_inventory,
    )
    if _needs_sidecar_aware_refresh(
        previous_record,
        current_fingerprint=current_fingerprint,
    ):
        return None
    previous_fingerprint = reuse_inventory.set_inventory_fingerprint(
        media_set,
        unsorted_root=unsorted_root,
        inventory_index=previous.inventory,
    )
    if (
        current_fingerprint is None
        or previous_fingerprint is None
        or not reuse_inventory.set_inventory_fingerprints_match(
            current_fingerprint,
            previous_fingerprint,
        )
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
    "SetReuseIndex",
    "build_set_reuse_index",
    "count_reused_set_reports",
    "reusable_set_record",
]
