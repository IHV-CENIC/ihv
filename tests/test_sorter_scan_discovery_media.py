"""Tests for sorter discovery media grouping helpers."""

from __future__ import annotations

from pathlib import Path

from ingestion.sorter.models import S3Context
from ingestion.sorter.scan_discovery_media import (
    media_paths_from_s3_keys,
)

from ingestion.sorter.scan_discovery_policy import (
    _folder_media_files as folder_media_files,
    _source_media_groups as source_media_groups,
)


def _s3_context(tmp_path: Path) -> S3Context:
    """Build a minimal S3 context for virtual-path helper tests."""

    return S3Context(
        bucket="ihv-cenic",
        prefix="IHV_UPLOAD/_unsorted",
        endpoint_url=None,
        virtual_root=Path("/s3/IHV_UPLOAD/_unsorted"),
        temp_root=tmp_path,
        keys=[],
        key_set=set(),
        object_map={},
    )


def test_media_paths_from_s3_keys_filters_supported_media(tmp_path: Path) -> None:
    """Only supported media suffixes should become virtual S3 media paths."""

    paths = media_paths_from_s3_keys(
        _s3_context(tmp_path),
        [
            "M3M/DJI_001/IMG_0001.JPG",
            "M3M/DJI_001/notes.txt",
            "Mini/DJI_001/DJI_0001.LRF",
        ],
    )

    assert [path.as_posix() for path in paths] == [
        "/s3/IHV_UPLOAD/_unsorted/M3M/DJI_001/IMG_0001.JPG",
        "/s3/IHV_UPLOAD/_unsorted/Mini/DJI_001/DJI_0001.LRF",
    ]


def test_source_media_groups_can_limit_m3m_to_direct_child_folders() -> None:
    """Non-recursive source grouping should ignore deeper nested media."""

    root = Path("/unsorted/M3M")
    direct = root / "DJI_001" / "IMG_0001.JPG"
    nested = root / "DJI_001" / "nested" / "IMG_0002.JPG"
    loose = root / "loose.JPG"

    groups = source_media_groups(
        root,
        [direct, nested, loose],
        recursive_child_folders=False,
    )

    assert groups.loose_media == [loose]
    assert groups.child_media_files == {root / "DJI_001": [direct]}


def test_source_media_groups_can_recurse_for_mini_capture_folders() -> None:
    """Recursive source grouping should use the exact nested media parent."""

    root = Path("/unsorted/Mini")
    nested = root / "2025-12-15" / "DCIM" / "DJI_001" / "DJI_0001.MP4"

    groups = source_media_groups(
        root,
        [nested],
        recursive_child_folders=True,
    )

    assert groups.child_media_files == {nested.parent: [nested]}
    assert groups.loose_media == []


def test_folder_media_files_groups_by_parent() -> None:
    """Generic folder discovery should group media files by parent directory."""

    first = Path("/unsorted/Other/A/IMG_0001.JPG")
    second = Path("/unsorted/Other/A/IMG_0002.JPG")
    third = Path("/unsorted/Other/B/IMG_0003.JPG")

    assert folder_media_files([first, second, third]) == {
        first.parent: [first, second],
        third.parent: [third],
    }
