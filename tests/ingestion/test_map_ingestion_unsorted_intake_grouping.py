"""Tests for direct source-specific unsorted-intake capture grouping."""

from __future__ import annotations

from pathlib import Path

import pytest

from ingestion.media import metadata_report_files
from ingestion.storage import object_grouping
from ingestion.storage import s3_scanner
from ingestion.sorting.metadata_report import inventory as sorted_metadata_report_inventory
from ingestion.intake import unsorted_intake
from ingestion.intake import unsorted_intake_grouping
from ingestion.intake import unsorted_intake_inventory
from ingestion.intake import unsorted_intake_paths
from ingestion.intake import unsorted_intake_sets
from ingestion.storage.object_grouping import relative_parent_path
from ingestion.intake.unsorted_intake_grouping import group_path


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


def test_group_path_keeps_a7cr_raw_and_heif_stills_in_one_capture() -> None:
    """Matching A7CR ARW/HIF stems must remain one logical still capture."""

    expected = "a7cr/DSC00147"

    assert group_path("a7cr/DSC00147.ARW") == expected
    assert group_path("a7cr/DSC00147.HIF") == expected
    assert group_path("a7cr/DSC00148.ARW") != expected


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


def test_grouping_consumers_use_the_direct_owner_without_a_path_facade() -> None:
    """Keep grouping out of the path-identity owner and all consumers on the direct module."""

    consumer_sources = [
        Path(module.__file__).read_text(encoding="utf-8")
        for module in (unsorted_intake, unsorted_intake_inventory, unsorted_intake_sets)
    ]

    assert unsorted_intake_grouping.__all__ == ["group_path"]
    assert object_grouping.__all__ == [
        "group_items_by_key",
        "latest_timestamp",
        "relative_parent_path",
    ]
    assert relative_parent_path("file.jpg") == ""
    assert relative_parent_path("set/file.jpg") == "set"
    assert metadata_report_files._relative_parent_path is relative_parent_path
    assert unsorted_intake_grouping._relative_parent_path is relative_parent_path
    assert sorted_metadata_report_inventory._relative_parent is relative_parent_path
    assert s3_scanner._relative_parent_path is relative_parent_path
    assert not hasattr(metadata_report_files, "relative_parent")
    assert not hasattr(unsorted_intake_grouping, "_parent_group_path")
    assert not hasattr(unsorted_intake_paths, "group_path")
    assert all("unsorted_intake_grouping import" in source for source in consumer_sources)
    assert all(
        "unsorted_intake_paths import group_path" not in source for source in consumer_sources
    )
