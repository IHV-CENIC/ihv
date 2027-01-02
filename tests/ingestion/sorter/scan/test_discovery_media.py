"""Tests for sorter discovery media grouping helpers."""

from __future__ import annotations

from pathlib import Path

from ingestion.sorter.models import S3Context
from ingestion.sorter.scan.discovery_media import (
    media_paths_from_s3_keys,
)

from ingestion.sorter.scan.discovery_s3 import discover_s3_media_sets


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


def test_s3_folder_order_and_depth(tmp_path: Path) -> None:
    """Keep root drone files last and omit deep M3M files. Keep generic folder names."""
    context = _s3_context(tmp_path)
    context.keys.extend(
        [
            "M3M/loose.JPG",
            "M3M/DJI_001/nested/IMG_0002.JPG",
            "M3M/DJI_001/IMG_0001.JPG",
            "Mini/DCIM/DJI_001/DJI_20260325150238_0001.MP4",
            "Mini/DJI_20260325151500_0002.JPG",
            "Other/B/IMG_0003.JPG",
            "Other/A/IMG_0002.JPG",
            "Other/A/IMG_0001.JPG",
        ]
    )
    sets = discover_s3_media_sets(context)
    assert [
        (
            item.source,
            str(item.set_path.relative_to(context.virtual_root)),
            [path.name for path in item.media_files],
        )
        for item in sets
    ] == [
        ("m3m", "M3M/DJI_001", ["IMG_0001.JPG"]),
        ("m3m", "M3M", ["loose.JPG"]),
        ("mini", "Mini/DCIM/DJI_001/DJI_20260325150238_0001", ["DJI_20260325150238_0001.MP4"]),
        ("mini", "Mini/DJI_20260325151500_0002", ["DJI_20260325151500_0002.JPG"]),
        ("Other", "Other/A", ["IMG_0001.JPG", "IMG_0002.JPG"]),
        ("Other", "Other/B", ["IMG_0003.JPG"]),
    ]
