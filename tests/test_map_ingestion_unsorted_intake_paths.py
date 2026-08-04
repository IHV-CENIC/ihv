"""Tests for unsorted-intake source paths and set-listing prefixes."""

from __future__ import annotations

import pytest

from map.ingestion.unsorted_intake_inventory import set_listing_prefix
from map.ingestion.unsorted_intake_paths import group_path, source_from_path


def test_group_path_collapses_i360_video_into_capture_key() -> None:
    """Group raw I360 video objects by their capture token rather than filename."""

    group = group_path("I360/DCIM/Camera01/VID_20260107_120100_00_022.insv")

    assert group == "I360/DCIM/Camera01/20260107_120100_022"


@pytest.mark.parametrize(
    "path",
    [
        "iPhone16/IMG_1475.MOV",
        "MetaGlasses/DCIM/VID_20260712_120000.MP4",
        "Phone/DCIM/IMG_20260712_120000.HEIC",
    ],
)
def test_group_path_analyzes_loose_source_media_individually(path: str) -> None:
    """Phone and glasses folders are containers, so each media stem is analyzed alone."""

    assert group_path(path) == path.rsplit(".", 1)[0]


def test_group_path_rejects_suffix_preserving_i360_lrv_proxy() -> None:
    """Reject the retired segmented LRV proxy name instead of treating it as a sidecar."""

    with pytest.raises(ValueError, match="Unsupported Insta360 LRV proxy"):
        group_path("I360/DCIM/Camera01/LRV_20260107_120100_01_022-004.lrv")


def test_group_path_collapses_m3m_dcim_files_to_camera_folder() -> None:
    """Group M3M DCIM files by camera folder instead of one set per file."""

    group = group_path("M3M/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002_D.JPG")

    assert group == "M3M/2025-12-15/DCIM/DJI_001"


def test_group_path_collapses_mini_files_by_dji_capture_token() -> None:
    """Group Mini media and sidecars by capture token inside multi-set folders."""

    expected = "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002"

    assert group_path("Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002_D.LRF") == expected
    assert group_path("Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002_D.SRT") == expected
    assert group_path("Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002_D.MP4") == expected
    assert group_path("Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002_D.JPG") == expected


def test_group_path_rejects_non_dji_mini_media() -> None:
    """Do not restore the former Mini folder-grouping fallback."""

    with pytest.raises(ValueError, match="Unsupported Mini intake object"):
        group_path("Mini/2025-12-15/DCIM/DJI_001/CLIP0001.MP4")


@pytest.mark.parametrize(
    ("path", "expected_source"),
    [
        ("iphone16/IMG_1475.MOV", "iphone"),
        ("iPhone/2026-07-12/Time-Lapse/IMG_1475.MOV", "iphone"),
        ("H4/2026-07-12/iPhone16/IMG_1476.HEIC", "iphone"),
        ("MetaGlasses/DCIM/VID_0001.MP4", "glasses"),
        ("Phone/DCIM/IMG_0001.HEIC", "phone"),
    ],
)
def test_source_from_path_normalizes_iphone_folder_labels(
    path: str,
    expected_source: str,
) -> None:
    """iPhone exports use one stable source token regardless of folder label."""

    assert source_from_path(path) == expected_source


def test_source_from_path_rejects_retired_insta360_source_alias() -> None:
    """Legacy source folder names should not become canonical I360 records."""

    source = "Insta360/DCIM/Camera01/VID_20260107_120100_00_022.insv"

    assert source_from_path(source) == "unknown"


def test_set_listing_prefix_lists_m3m_flight_folder_directly() -> None:
    """M3M flight folders are real prefixes; Mini/I360 capture groups are virtual."""

    root = "IHV_UPLOAD/_unsorted"

    assert (
        set_listing_prefix(root, "M3M/DJI_202606011327_002")
        == "IHV_UPLOAD/_unsorted/M3M/DJI_202606011327_002/"
    )
    assert (
        set_listing_prefix(root, "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002")
        == "IHV_UPLOAD/_unsorted/Mini/2025-12-15/DCIM/DJI_001"
    )
    assert (
        set_listing_prefix(root, "I360/DCIM/Camera01/20260107_120100_022")
        == "IHV_UPLOAD/_unsorted/I360/DCIM/Camera01"
    )
