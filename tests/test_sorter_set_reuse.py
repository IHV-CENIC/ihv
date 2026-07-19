"""Tests for unchanged-set reuse in the standalone sorter."""

from __future__ import annotations

from pathlib import Path

from scripts.ihv_sorter.models import MediaSet
from scripts.ihv_sorter import set_reuse
from scripts.ihv_sorter import set_reuse_index
from scripts.ihv_sorter import set_reuse_inventory
from scripts.ihv_sorter.set_report_records import GPS_ASSIGNMENT_REPORT_VERSION

from sorter_reporting_support import build_media_set


def test_reuse_modules_expose_only_their_declared_surfaces() -> None:
    """Keep reuse helpers private to the decision and index owners."""

    assert "reuse_fingerprints" not in set_reuse.__dict__
    assert "reuse_inventory" not in set_reuse.__dict__
    assert "reuse_refresh_policy" not in set_reuse.__dict__
    assert "SetReuseIndex" not in set_reuse.__dict__
    assert set(set_reuse.__all__) == {
        "count_reused_set_reports",
        "reusable_set_record",
    }
    assert "reuse_inventory" not in set_reuse_index.__dict__
    assert set(set_reuse_index.__all__) == {
        "SetReuseIndex",
        "build_set_reuse_index",
    }


def _entry(path: str, *, size: int = 10, modified: str = "2026-06-02T00:00:00Z"):
    """Build a minimal inventory entry."""
    return {
        "path": path,
        "type": "file",
        "size": size,
        "modified": modified,
        "etag": None,
    }


def test_reusable_set_record_copies_unchanged_previous_record(tmp_path: Path) -> None:
    """Reuse a previous set record when all relevant inventory entries match."""
    unsorted_root = tmp_path / "unsorted"
    media_set = build_media_set(
        unsorted_root,
        source="M3M",
        set_name="DJI_001",
        file_names=["DJI_0001.JPG", "flight.srt"],
    )
    inventory = {
        "M3M/DJI_001": {
            "path": "M3M/DJI_001",
            "type": "directory",
            "size": None,
            "modified": None,
            "etag": None,
        },
        "M3M/DJI_001/DJI_0001.JPG": _entry("M3M/DJI_001/DJI_0001.JPG"),
        "M3M/DJI_001/flight.srt": _entry("M3M/DJI_001/flight.srt", size=5),
    }
    previous = set_reuse_index.build_set_reuse_index(
        {
            "generated_at": "2026-06-02T01:00:00Z",
            "inventory": inventory,
            "sets": [{"set": "M3M/DJI_001", "assigned_blocks": "A"}],
        }
    )

    reused = set_reuse.reusable_set_record(
        media_set,
        unsorted_root=unsorted_root,
        current_inventory=set_reuse_inventory.build_inventory_path_index(inventory),
        previous=previous,
    )

    assert reused is not None
    assert reused["set"] == "M3M/DJI_001"
    assert reused["assigned_blocks"] == "A"
    assert reused["reused_from_previous_report"] is True
    assert reused["reused_previous_generated_at"] == "2026-06-02T01:00:00Z"


def test_reusable_set_record_rejects_changed_or_failed_previous_record(
    tmp_path: Path,
) -> None:
    """Changed inventory and previous failed records should be freshly processed."""
    unsorted_root = tmp_path / "unsorted"
    media_path = unsorted_root / "I360" / "Camera01" / "VID_20260602_120000_00_001.insv"
    media_set = MediaSet(
        source="I360",
        mode="i360-video-set",
        set_path=media_path,
        media_files=[media_path],
    )
    inventory = {
        "I360/Camera01/VID_20260602_120000_00_001.insv": _entry(
            "I360/Camera01/VID_20260602_120000_00_001.insv",
            size=100,
        ),
        "I360/Camera01/VID_20260602_120000_00_001.srt": _entry(
            "I360/Camera01/VID_20260602_120000_00_001.srt",
            size=5,
        ),
    }
    changed_inventory = {
        **inventory,
        "I360/Camera01/VID_20260602_120000_00_001.srt": _entry(
            "I360/Camera01/VID_20260602_120000_00_001.srt",
            size=6,
        ),
    }
    previous = set_reuse_index.build_set_reuse_index(
        {
            "inventory": inventory,
            "sets": [{"set": "I360/Camera01/VID_20260602_120000_00_001.insv"}],
        }
    )
    failed_previous = set_reuse_index.build_set_reuse_index(
        {
            "inventory": inventory,
            "sets": [
                {
                    "set": "I360/Camera01/VID_20260602_120000_00_001.insv",
                    "status": "failed",
                }
            ],
        }
    )

    assert (
        set_reuse.reusable_set_record(
            media_set,
            unsorted_root=unsorted_root,
            current_inventory=set_reuse_inventory.build_inventory_path_index(
                changed_inventory
            ),
            previous=previous,
        )
        is None
    )
    assert (
        set_reuse.reusable_set_record(
            media_set,
            unsorted_root=unsorted_root,
            current_inventory=set_reuse_inventory.build_inventory_path_index(inventory),
            previous=failed_previous,
        )
        is None
    )


def test_reusable_set_record_tolerates_s3_previous_and_local_current_metadata(
    tmp_path: Path,
) -> None:
    """Reuse across S3 and CephFS inventory when path and size still match."""
    unsorted_root = tmp_path / "unsorted"
    media_path = unsorted_root / "I360" / "Camera01" / "VID_20250826_120921_00_001.insv"
    media_set = MediaSet(
        source="I360",
        mode="i360-video-set",
        set_path=media_path,
        media_files=[media_path],
    )
    rel_path = "I360/Camera01/VID_20250826_120921_00_001.insv"
    current_inventory = {
        rel_path: _entry(
            rel_path,
            size=14_879_478_097,
            modified="2025-08-26T18:25:23+00:00",
        ),
    }
    previous_inventory = {
        rel_path: {
            **_entry(
                rel_path,
                size=14_879_478_097,
                modified="2026-02-26T21:33:22.870000+00:00",
            ),
            "etag": "68bc6c7767d2339073b9769c4cf5c1e8-3",
        },
    }
    previous = set_reuse_index.build_set_reuse_index(
        {
            "inventory": previous_inventory,
            "sets": [{"set": rel_path, "assigned_blocks": "A"}],
        }
    )

    reused = set_reuse.reusable_set_record(
        media_set,
        unsorted_root=unsorted_root,
        current_inventory=set_reuse_inventory.build_inventory_path_index(current_inventory),
        previous=previous,
    )

    assert reused is not None
    assert reused["set"] == rel_path


def test_reusable_set_record_reprocesses_unversioned_unknown_with_sidecar(
    tmp_path: Path,
) -> None:
    """Old UNKNOWN records with current GPS sidecars should not be reused."""
    unsorted_root = tmp_path / "unsorted"
    rel_path = "M3M/DJI_202603251120_004/DJI_20260325120628_0291_D_point40.MP4"
    sidecar_rel = rel_path[:-4] + ".SRT"
    media_path = unsorted_root / rel_path
    media_set = MediaSet(
        source="M3M",
        mode="i360-video-set",
        set_path=media_path,
        media_files=[media_path],
    )
    inventory = {
        rel_path: _entry(rel_path, size=3_735_442_479),
        sidecar_rel: _entry(sidecar_rel, size=4_194_304),
    }
    previous = set_reuse_index.build_set_reuse_index(
        {
            "inventory": inventory,
            "sets": [
                {
                    "set": rel_path,
                    "assigned_blocks": "UNKNOWN",
                    "primary_block": "UNKNOWN",
                    "routing_note": "No GPS hits found",
                    "assignment_stats": {
                        "direct_assignments": 1,
                        "inferred_assignments": 0,
                        "unknown_assignments": 1,
                    },
                }
            ],
        }
    )

    assert (
        set_reuse.reusable_set_record(
            media_set,
            unsorted_root=unsorted_root,
            current_inventory=set_reuse_inventory.build_inventory_path_index(inventory),
            previous=previous,
        )
        is None
    )


def test_reusable_set_record_reprocesses_stale_outside_polygon_note(
    tmp_path: Path,
) -> None:
    """Pre-refresh outside-polygon records need the nearest-block display refresh."""
    unsorted_root = tmp_path / "unsorted"
    rel_path = "M3M/DJI_202606031532_007"
    media_path = unsorted_root / rel_path
    media_file_rel = f"{rel_path}/DJI_20260603153340_0001_D.JPG"
    media_set = MediaSet(
        source="M3M",
        mode="folder-set",
        set_path=media_path,
        media_files=[unsorted_root / media_file_rel],
    )
    inventory = {media_file_rel: _entry(media_file_rel, size=123)}
    previous = set_reuse_index.build_set_reuse_index(
        {
            "inventory": inventory,
            "sets": [
                {
                    "set": rel_path,
                    "assigned_blocks": "UNKNOWN (12/12, 100%)",
                    "primary_block": "UNKNOWN",
                    "routing_note": "No known block hits found",
                    "gps_assignment_version": GPS_ASSIGNMENT_REPORT_VERSION - 1,
                }
            ],
        }
    )

    assert (
        set_reuse.reusable_set_record(
            media_set,
            unsorted_root=unsorted_root,
            current_inventory=set_reuse_inventory.build_inventory_path_index(inventory),
            previous=previous,
        )
        is None
    )


def test_reusable_set_record_reuses_versioned_unknown_with_sidecar(
    tmp_path: Path,
) -> None:
    """Once sidecar-aware code has processed a set, unchanged UNKNOWNs can be reused."""
    unsorted_root = tmp_path / "unsorted"
    rel_path = "M3M/DJI_202603251120_004/DJI_20260325120628_0291_D_point40.MP4"
    sidecar_rel = rel_path[:-4] + ".SRT"
    media_path = unsorted_root / rel_path
    media_set = MediaSet(
        source="M3M",
        mode="i360-video-set",
        set_path=media_path,
        media_files=[media_path],
    )
    inventory = {
        rel_path: _entry(rel_path, size=3_735_442_479),
        sidecar_rel: _entry(sidecar_rel, size=4_194_304),
    }
    previous = set_reuse_index.build_set_reuse_index(
        {
            "inventory": inventory,
            "sets": [
                {
                    "set": rel_path,
                    "assigned_blocks": "UNKNOWN",
                    "primary_block": "UNKNOWN",
                    "routing_note": "No GPS hits found",
                    "gps_assignment_version": GPS_ASSIGNMENT_REPORT_VERSION,
                }
            ],
        }
    )

    reused = set_reuse.reusable_set_record(
        media_set,
        unsorted_root=unsorted_root,
        current_inventory=set_reuse_inventory.build_inventory_path_index(inventory),
        previous=previous,
    )

    assert reused is not None
    assert reused["set"] == rel_path
