"""Tests for the direct I360 capture-discovery owner."""

from __future__ import annotations

from pathlib import Path

from scripts.ihv_sorter import scan_discovery_i360
from scripts.ihv_sorter import scan_discovery_sources
from scripts.ihv_sorter.scan_discovery_i360 import (
    build_i360_video_sets,
    canonical_i360_video_key,
    i360_lrv_proxy_name,
)


def test_canonical_i360_video_key_normalizes_segmented_capture_names() -> None:
    """Keep segmented I360 video names on their capture-level key."""
    assert (
        canonical_i360_video_key("vid_20260107_120100_00_023-004.insv")
        == "VID_20260107_120100_00_023"
    )
    assert canonical_i360_video_key("CLIP_0001.mov") == ""


def test_i360_lrv_proxy_name_uses_only_capture_level_name() -> None:
    """Keep segmented INSV media on the canonical LRV proxy name."""
    assert (
        i360_lrv_proxy_name("VID_20260107_120100_00_023-004.insv")
        == "LRV_20260107_120100_01_023.lrv"
    )
    assert i360_lrv_proxy_name("VID_20260107_120100_00_023.mp4") == ""


def test_i360_video_sets_prefer_insv_and_keep_unkeyed_videos() -> None:
    """Build one preferred set per I360 capture without dropping unrelated videos."""
    source_root = Path("/unsorted/I360")

    sets = build_i360_video_sets(
        "I360",
        [
            source_root / "VID_20260107_120100_00_023.mp4",
            source_root / "VID_20260107_120100_00_023.insv",
            source_root / "VID_20260107_120100_00_023-004.insv",
            source_root / "CLIP_0001.mov",
        ],
    )

    assert [media_set.mode for media_set in sets] == ["i360-video-set", "i360-video-set"]
    assert [media_set.set_path.name for media_set in sets] == [
        "VID_20260107_120100_00_023-004.insv",
        "CLIP_0001.mov",
    ]
    assert [media_set.media_files for media_set in sets] == [
        [source_root / "VID_20260107_120100_00_023-004.insv"],
        [source_root / "CLIP_0001.mov"],
    ]


def test_generic_source_owner_does_not_reexport_i360_capture_policy() -> None:
    """Keep I360 keys, proxies, and set construction at their direct owner boundary."""
    for name in (
        "build_i360_video_sets",
        "canonical_i360_video_key",
        "i360_lrv_proxy_name",
    ):
        assert name not in scan_discovery_sources.__all__
        assert not hasattr(scan_discovery_sources, name)
    assert not hasattr(scan_discovery_i360, "i360_lrv_proxy_names")
