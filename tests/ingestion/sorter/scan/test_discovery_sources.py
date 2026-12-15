"""Tests for standalone sorter source-discovery grouping."""

from __future__ import annotations

from pathlib import Path

import pytest

from ingestion.sorter.scan import discovery_policy
from ingestion.sorter.scan import discovery_media
from ingestion.sorter.models import MediaSet, S3Context
from ingestion.sorter.scan.discovery_local import discover_local_media_sets
from ingestion.sorter.scan.discovery_policy import discover_media_sets
from ingestion.sorter.scan.discovery_s3 import discover_s3_media_sets
from ingestion.sorter.scan.discovery_media import MEDIA_EXTS, VIDEO_EXTS
from ingestion.sorter.scan.discovery_policy import (
    MINI_TIMESTAMP_SET_MODE,
    _build_m3m_folder_sets as build_m3m_folder_sets,
    _build_mini_timestamp_sets as build_mini_timestamp_sets,
)
from ingestion.sorter.reports.set_record import build_set_report_record
from tests.support.sorter_reporting_support import minimal_date_info, m3m_assignment_with_gps

REPO_ROOT = Path(__file__).resolve().parents[4]


class _FakeSourceInventory:
    """Expose deterministic media while recording lazy policy loads."""

    def __init__(self, name: str, root: Path, calls: list[str]) -> None:
        """Initialize one fake source inventory.

        Args:
            name: Source label consumed by filtering policy.
            root: Virtual source root used for generic folder grouping.
            calls: Mutable load log shared by the test.
        """

        self.name = name
        self.root = root
        self._calls = calls

    def media_files(self) -> list[Path]:
        """Record the lazy load and return one generic media file."""
        self._calls.append(self.name)
        return [self.root / "set" / f"{self.name}.jpg"]


def _media_names(media_set: MediaSet) -> list[str]:
    """Return the file names in one discovered media set."""
    return [path.name for path in media_set.media_files]


def _touch(path: Path) -> None:
    """Create one empty media fixture file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")


def test_mini_source_sets_group_files_by_capture_timestamp() -> None:
    """Split one Mini folder into timestamp-keyed logical media sets."""
    source_root = Path("/unsorted/Mini")
    child = source_root / "DJI_001"

    sets = build_mini_timestamp_sets(
        "mini",
        source_root=source_root,
        child_media_files={
            child: [
                child / "DJI_20260325150238_0001.MP4",
                child / "DJI_20260325150238_0001.LRF",
                child / "DJI_20260325150238_0001_D.JPG",
                child / "DJI_20260325151500_0002.MP4",
                child / "DJI_20260325151500_0002.LRF",
            ]
        },
        loose_media=[],
    )

    assert [media_set.mode for media_set in sets] == [
        MINI_TIMESTAMP_SET_MODE,
        MINI_TIMESTAMP_SET_MODE,
    ]
    assert [media_set.set_path for media_set in sets] == [
        child / "DJI_20260325150238_0001",
        child / "DJI_20260325151500_0002",
    ]
    assert _media_names(sets[0]) == [
        "DJI_20260325150238_0001.LRF",
        "DJI_20260325150238_0001.MP4",
        "DJI_20260325150238_0001_D.JPG",
    ]
    assert _media_names(sets[1]) == [
        "DJI_20260325151500_0002.LRF",
        "DJI_20260325151500_0002.MP4",
    ]
    assert ".lrf" in MEDIA_EXTS
    assert ".lrf" in VIDEO_EXTS


def test_local_mini_discovery_recurses_to_nested_capture_folders(
    tmp_path: Path,
) -> None:
    """Discover nested Mini DCIM files before grouping them by timestamp."""
    mini_root = tmp_path / "Mini"
    capture_folder = mini_root / "2025-12-15" / "DCIM" / "DJI_001"
    _touch(capture_folder / "DJI_20251214155315_0002.LRF")
    _touch(capture_folder / "DJI_20251214155315_0002.MP4")
    _touch(capture_folder / "DJI_20251214155315_0002_D.JPG")

    sets = discover_local_media_sets(mini_root)

    assert len(sets) == 1
    assert sets[0].mode == MINI_TIMESTAMP_SET_MODE
    assert sets[0].set_path.relative_to(mini_root).as_posix() == (
        "2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002"
    )
    assert _media_names(sets[0]) == [
        "DJI_20251214155315_0002.LRF",
        "DJI_20251214155315_0002.MP4",
        "DJI_20251214155315_0002_D.JPG",
    ]


def test_s3_mini_discovery_recurses_to_nested_capture_folders(tmp_path: Path) -> None:
    """Discover nested Mini S3 keys before grouping them by timestamp."""
    prefix = "IHV_UPLOAD/_unsorted"
    rel_files = [
        "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002.LRF",
        "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002.MP4",
        "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002_D.JPG",
    ]
    keys = [f"{prefix}/{rel}" for rel in rel_files]
    s3ctx = S3Context(
        bucket="ihv-cenic",
        prefix=prefix,
        endpoint_url=None,
        virtual_root=Path("/s3/IHV_UPLOAD/_unsorted"),
        temp_root=tmp_path,
        keys=keys,
        key_set=set(keys),
        object_map={},
    )

    sets = discover_s3_media_sets(s3ctx)

    assert len(sets) == 1
    assert sets[0].mode == MINI_TIMESTAMP_SET_MODE
    assert sets[0].set_path.relative_to(s3ctx.virtual_root).as_posix() == (
        "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002"
    )
    assert _media_names(sets[0]) == [
        "DJI_20251214155315_0002.LRF",
        "DJI_20251214155315_0002.MP4",
        "DJI_20251214155315_0002_D.JPG",
    ]


def test_local_m3m_discovery_uses_direct_child_media_only(tmp_path: Path) -> None:
    """Group direct M3M child media and ignore nested files below that set folder."""
    m3m_root = tmp_path / "M3M"
    capture_folder = m3m_root / "DJI_202603251502_001"
    _touch(capture_folder / "IMG_0001.JPG")
    _touch(capture_folder / "DJI_0001.MP4")
    _touch(capture_folder / "nested" / "IMG_0002.JPG")
    _touch(m3m_root / "loose.JPG")

    sets = discover_local_media_sets(m3m_root)

    assert [(media_set.mode, media_set.set_path) for media_set in sets] == [
        ("folder-set", capture_folder),
        ("folder-set", m3m_root),
    ]
    assert _media_names(sets[0]) == ["DJI_0001.MP4", "IMG_0001.JPG"]
    assert _media_names(sets[1]) == ["loose.JPG"]


def test_s3_m3m_discovery_uses_direct_child_media_only(tmp_path: Path) -> None:
    """Use the same direct-child M3M grouping for virtual S3 paths."""
    prefix = "IHV_UPLOAD/_unsorted/M3M"
    rel_files = [
        "DJI_202603251502_001/IMG_0001.JPG",
        "DJI_202603251502_001/DJI_0001.MP4",
        "DJI_202603251502_001/nested/IMG_0002.JPG",
        "loose.JPG",
    ]
    keys = [f"{prefix}/{rel}" for rel in rel_files]
    s3ctx = S3Context(
        bucket="ihv-cenic",
        prefix=prefix,
        endpoint_url=None,
        virtual_root=Path("/s3/IHV_UPLOAD/_unsorted/M3M"),
        temp_root=tmp_path,
        keys=keys,
        key_set=set(keys),
        object_map={},
    )

    sets = discover_s3_media_sets(s3ctx)

    assert [(media_set.mode, media_set.set_path) for media_set in sets] == [
        ("folder-set", s3ctx.virtual_root / "DJI_202603251502_001"),
        ("folder-set", s3ctx.virtual_root),
    ]
    assert _media_names(sets[0]) == ["DJI_0001.MP4", "IMG_0001.JPG"]
    assert _media_names(sets[1]) == ["loose.JPG"]


def test_shared_policy_filters_before_loading_and_stops_at_run_limit() -> None:
    """Load only an included source needed to satisfy the shared set limit."""
    calls: list[str] = []
    sources = [
        _FakeSourceInventory("Skip", Path("/unsorted/Skip"), calls),
        _FakeSourceInventory("Camera", Path("/unsorted/Camera"), calls),
        _FakeSourceInventory("Later", Path("/unsorted/Later"), calls),
    ]

    sets = discover_media_sets(
        sources,
        max_sets=1,
        include_sources={"camera", "later"},
    )

    assert calls == ["Camera"]
    assert [(media_set.source, media_set.set_path) for media_set in sets] == [
        ("Camera", Path("/unsorted/Camera/set")),
    ]


def test_mini_source_sets_reject_non_dji_media() -> None:
    """Reject non-DJI Mini media instead of restoring fallback grouping."""
    source_root = Path("/unsorted/Mini")
    child = source_root / "misc"

    with pytest.raises(ValueError, match="Unsupported Mini media filename"):
        build_mini_timestamp_sets(
            "mini",
            source_root=source_root,
            child_media_files={
                child: [
                    child / "CLIP0001.MP4",
                    child / "IMG0001.JPG",
                ]
            },
            loose_media=[],
        )


def test_m3m_source_sets_keep_mixed_child_media_together() -> None:
    """M3M folder ownership keeps stills and videos in one immediate-child set."""
    source_root = Path("/unsorted/M3M")
    child = source_root / "DJI_001"

    sets = build_m3m_folder_sets(
        "m3m",
        source_root=source_root,
        child_media_files={
            child: [child / "DJI_0001.MP4", child / "IMG_0001.JPG"],
        },
        loose_media=[],
    )

    assert [(media_set.mode, media_set.set_path) for media_set in sets] == [
        ("folder-set", child),
    ]
    assert _media_names(sets[0]) == ["DJI_0001.MP4", "IMG_0001.JPG"]


def test_retired_generic_drone_dispatch_does_not_return() -> None:
    """Keep discovery on direct traversal and source-specific owners."""
    for name in ("_build_folder_drone_source_sets", "build_drone_source_sets"):
        assert name not in discovery_policy.__all__
        assert not hasattr(discovery_policy, name)
    assert "build_drone_sets_from_groups" not in discovery_media.__all__
    assert not hasattr(discovery_media, "build_drone_sets_from_groups")
    assert not (REPO_ROOT / "ingestion/sorter/scan_discovery.py").exists()
    assert not (REPO_ROOT / "ingestion/sorter/scan/discovery.py").exists()

    run_source = (REPO_ROOT / "ingestion/sorter/sort_unsorted_media_by_block.py").read_text(
        encoding="utf-8"
    )
    assert "scan.discovery_local import discover_local_media_sets" in run_source
    assert "scan.discovery_s3 import discover_s3_media_sets" in run_source
    assert "scan.discovery import" not in run_source


def test_mini_timestamp_set_destination_uses_logical_set_leaf() -> None:
    """Use the Mini timestamp key as the set destination folder."""
    source_root = Path("/unsorted/Mini")
    media_set = MediaSet(
        source="mini",
        mode=MINI_TIMESTAMP_SET_MODE,
        set_path=source_root / "DJI_001" / "DJI_20260325150238_0001",
        media_files=[
            source_root / "DJI_001" / "DJI_20260325150238_0001.LRF",
            source_root / "DJI_001" / "DJI_20260325150238_0001.MP4",
        ],
    )

    date_info = minimal_date_info()
    date_info.created_date = "2026-03-25"
    media_set.media_files.append(source_root / "DJI_001" / "DJI_20260325150238_0001.JPG")
    assignments = [
        m3m_assignment_with_gps(media_set.media_files[0].name, -122.9, 38.5, "G"),
        m3m_assignment_with_gps(media_set.media_files[1].name, -122.9, 38.5, "N"),
        m3m_assignment_with_gps(media_set.media_files[2].name, -122.9, 38.5, "G"),
    ]
    report = build_set_report_record(source_root, media_set, assignments, date_info)
    assert report["destination"] == "IHV_BLOCKS/G/2026-03-25/MINI/DJI_20260325150238_0001"
    assert report["filename_chunks"][1]["destination"] == (
        "IHV_BLOCKS/N/2026-03-25/MINI/DJI_20260325150238_0001.MP4"
    )
