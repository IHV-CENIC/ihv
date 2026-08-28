"""Tests for unsorted-intake source paths and set-listing prefixes."""

from __future__ import annotations

import pytest

from map.ingestion.unsorted_intake_inventory import set_listing_prefix
from map.ingestion.unsorted_intake_paths import capture_date_for_set, source_from_path


@pytest.mark.parametrize(
    ("path", "expected_source"),
    [
        ("iphone16/IMG_1475.MOV", "iphone"),
        ("iPhone/2026-07-12/Time-Lapse/IMG_1475.MOV", "iphone"),
        ("H4/2026-07-12/iPhone16/IMG_1476.HEIC", "iphone"),
        ("MetaGlasses/DCIM/VID_0001.MP4", "glasses"),
        ("Phone/DCIM/IMG_0001.HEIC", "phone"),
        ("a7cr/DSC00147.ARW", "a7cr"),
        ("Sony A7CR/DCIM/DSC00147.HIF", "a7cr"),
    ],
)
def test_source_from_path_normalizes_iphone_folder_labels(
    path: str,
    expected_source: str,
) -> None:
    """iPhone exports use one stable source token regardless of folder label."""

    assert source_from_path(path) == expected_source


def test_capture_date_uses_embedded_camera_metadata_before_s3_upload_time() -> None:
    """Camera capture time should beat an upload timestamp when filenames lack dates."""

    capture = capture_date_for_set(
        [
            {
                "filename_metadata": {},
                "embedded_gps_metadata": {
                    "capture_datetime": "2026-08-06T16:12:57",
                    "capture_datetime_source": "DateTimeOriginal",
                },
            }
        ],
        "a7cr/DSC00147",
        [],
    )

    assert capture == {"capture_date": "2026-08-06", "source": "embedded_metadata"}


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
