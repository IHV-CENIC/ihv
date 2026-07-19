"""Tests for standalone sorter source-discovery grouping."""

from __future__ import annotations

from pathlib import Path

from map.ingestion.dji_capture_keys import dji_capture_key
from scripts.ihv_sorter.models import MediaSet, S3Context
from scripts.ihv_sorter.scan_discovery import discover_sets, discover_sets_from_s3
from scripts.ihv_sorter.scan_discovery_sources import (
    MEDIA_EXTS,
    MINI_TIMESTAMP_SET_MODE,
    VIDEO_EXTS,
    build_drone_source_sets,
)
from scripts.ihv_sorter.set_report_chunks import build_destination_path


def _media_names(media_set: MediaSet) -> list[str]:
    """Return the file names in one discovered media set."""
    return [path.name for path in media_set.media_files]


def _touch(path: Path) -> None:
    """Create one empty media fixture file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")


def test_dji_capture_key_reads_timestamp_and_index() -> None:
    """Normalize Mini capture keys from DJI media filenames."""
    assert dji_capture_key("DJI_20260325150238_0001_D.MP4") == "DJI_20260325150238_0001"
    assert dji_capture_key("dji_20260325150238.lrf") == "DJI_20260325150238"
    assert dji_capture_key("VID_20260325150238_0001.MP4") == ""


def test_mini_source_sets_group_files_by_capture_timestamp() -> None:
    """Split one Mini folder into timestamp-keyed logical media sets."""
    source_root = Path("/unsorted/Mini")
    child = source_root / "DJI_001"

    sets = build_drone_source_sets(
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

    sets = discover_sets(mini_root)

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

    sets = discover_sets_from_s3(s3ctx)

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
    _touch(capture_folder / "nested" / "IMG_0002.JPG")
    _touch(m3m_root / "loose.JPG")

    sets = discover_sets(m3m_root)

    assert [(media_set.mode, media_set.set_path) for media_set in sets] == [
        ("folder-set", capture_folder),
        ("folder-set", m3m_root),
    ]
    assert _media_names(sets[0]) == ["IMG_0001.JPG"]
    assert _media_names(sets[1]) == ["loose.JPG"]


def test_s3_m3m_discovery_uses_direct_child_media_only(tmp_path: Path) -> None:
    """Use the same direct-child M3M grouping for virtual S3 paths."""
    prefix = "IHV_UPLOAD/_unsorted/M3M"
    rel_files = [
        "DJI_202603251502_001/IMG_0001.JPG",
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

    sets = discover_sets_from_s3(s3ctx)

    assert [(media_set.mode, media_set.set_path) for media_set in sets] == [
        ("folder-set", s3ctx.virtual_root / "DJI_202603251502_001"),
        ("folder-set", s3ctx.virtual_root),
    ]
    assert _media_names(sets[0]) == ["IMG_0001.JPG"]
    assert _media_names(sets[1]) == ["loose.JPG"]


def test_mini_source_sets_keep_legacy_fallback_for_unmatched_files() -> None:
    """Keep unmatched Mini files in the old video/image fallback flow."""
    source_root = Path("/unsorted/Mini")
    child = source_root / "misc"

    sets = build_drone_source_sets(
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

    assert [(media_set.mode, media_set.set_path) for media_set in sets] == [
        ("i360-video-set", child / "CLIP0001.MP4"),
        ("folder-set", child),
    ]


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

    assert (
        build_destination_path(media_set, "G", "2026-03-25")
        == "IHV_BLOCKS/G/2026-03-25/MINI/DJI_20260325150238_0001"
    )
    assert (
        build_destination_path(
            media_set,
            "N",
            "2026-03-25",
            file_name="DJI_20260325150238_0001.MP4",
        )
        == "IHV_BLOCKS/N/2026-03-25/MINI/DJI_20260325150238_0001.MP4"
    )
