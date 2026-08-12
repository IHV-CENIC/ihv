"""Refresh policy helpers for sorter set-record reuse."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts.ihv_sorter.gps_sidecar import SIDECAR_POINT_EXTS
from scripts.ihv_sorter.block_hit_summaries import UNKNOWN_BLOCK
from scripts.ihv_sorter.set_report_records import GPS_ASSIGNMENT_REPORT_VERSION


def _record_gps_assignment_version(record: dict[str, Any]) -> int:
    """Return the GPS assignment version marker on a prior set record."""

    try:
        return int(record.get("gps_assignment_version") or 0)
    except (TypeError, ValueError):
        return 0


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


def needs_sidecar_aware_refresh(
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

    if _record_gps_assignment_version(previous_record) >= GPS_ASSIGNMENT_REPORT_VERSION:
        return False
    if _record_has_stale_outside_polygon_note(previous_record):
        return True
    return _record_has_unresolved_gps(previous_record) and _fingerprint_has_gps_sidecar(
        current_fingerprint
    )


__all__ = ["needs_sidecar_aware_refresh"]
