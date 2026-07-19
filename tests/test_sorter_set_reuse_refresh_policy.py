"""Tests for sorter set-reuse refresh policy decisions."""

from __future__ import annotations

from scripts.ihv_sorter import set_reuse_refresh_policy
from scripts.ihv_sorter.set_report_records import GPS_ASSIGNMENT_REPORT_VERSION


def _fingerprint_with_entries(*paths: str) -> dict[str, object]:
    """Build a minimal fingerprint payload containing inventory entry paths."""

    return {"entries": [{"path": path} for path in paths]}


def test_unversioned_unknown_with_sidecar_needs_refresh() -> None:
    """Old UNKNOWN records should be reprocessed when current inventory has GPS sidecars."""

    previous_record = {
        "assigned_blocks": "UNKNOWN",
        "primary_block": "UNKNOWN",
        "routing_note": "No GPS hits found",
        "assignment_stats": {
            "direct_assignments": 1,
            "unknown_assignments": 1,
        },
    }

    assert set_reuse_refresh_policy.needs_sidecar_aware_refresh(
        previous_record,
        current_fingerprint=_fingerprint_with_entries("M3M/set/file.SRT"),
    )


def test_stale_outside_polygon_note_needs_refresh_without_sidecar() -> None:
    """Old outside-polygon wording should refresh even without sidecar evidence."""

    assert set_reuse_refresh_policy.needs_sidecar_aware_refresh(
        {
            "routing_note": "No known block hits found",
            "gps_assignment_version": GPS_ASSIGNMENT_REPORT_VERSION - 1,
        },
        current_fingerprint=_fingerprint_with_entries("M3M/set/file.JPG"),
    )


def test_versioned_unknown_with_sidecar_can_be_reused() -> None:
    """Current-version UNKNOWN records have already passed the sidecar-aware policy."""

    assert not set_reuse_refresh_policy.needs_sidecar_aware_refresh(
        {
            "assigned_blocks": "UNKNOWN",
            "primary_block": "UNKNOWN",
            "routing_note": "No GPS hits found",
            "gps_assignment_version": GPS_ASSIGNMENT_REPORT_VERSION,
        },
        current_fingerprint=_fingerprint_with_entries("M3M/set/file.SRT"),
    )


def test_unversioned_unknown_without_sidecar_can_be_reused() -> None:
    """Unversioned UNKNOWN records only refresh when current evidence can improve them."""

    assert not set_reuse_refresh_policy.needs_sidecar_aware_refresh(
        {
            "assigned_blocks": "UNKNOWN",
            "primary_block": "UNKNOWN",
            "routing_note": "No GPS hits found",
        },
        current_fingerprint=_fingerprint_with_entries("M3M/set/file.JPG"),
    )
