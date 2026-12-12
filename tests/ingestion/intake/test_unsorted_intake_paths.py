"""Tests for unsorted-intake source paths and set-listing prefixes."""

from __future__ import annotations

from pathlib import Path

import pytest

from ingestion.intake.unsorted_intake_inventory import set_listing_prefix
from ingestion.intake.unsorted_intake_paths import capture_date_for_set, source_from_path
from ingestion.contracts.filename_metadata import parse_filename_metadata
from ingestion.media.gps_evidence.embedded_local import extract_local_embedded_gps_metadata
from ingestion.storage.s3_media_objects import S3MediaObject
from tests.support.subprocess_test_support import RecordingTextCommandRunner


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


def test_capture_date_converts_aware_embedded_timestamp_to_pacific() -> None:
    """Aware camera metadata uses the Pacific calendar day rather than its UTC date."""

    capture = capture_date_for_set(
        [
            {
                "filename_metadata": {},
                "embedded_gps_metadata": {
                    "capture_datetime": "2026-05-28T06:30:00+00:00",
                },
            }
        ],
        "a7cr/DSC00148",
        [],
    )

    assert capture == {"capture_date": "2026-05-27", "source": "embedded_metadata"}


def test_capture_date_converts_s3_fallback_timestamp_to_pacific() -> None:
    """UTC object timestamps cannot move an undated capture into the next local day."""

    capture = capture_date_for_set(
        [],
        "unknown/capture",
        [
            S3MediaObject(
                bucket="ihv-cenic",
                key="IHV_UPLOAD/_unsorted/unknown/capture.jpg",
                relative_path="unknown/capture.jpg",
                size=1,
                last_modified="2026-05-28T06:30:00+00:00",
                etag="etag",
            )
        ],
    )

    assert capture == {"capture_date": "2026-05-27", "source": "s3_last_modified"}


@pytest.mark.parametrize("folder_date", ["2025-12-15", "2026-01-08"])
def test_mini_filename_date_beats_conflicting_copy_folder(folder_date: str) -> None:
    """Both reviewed copies of one Mini capture must retain its December 14 identity."""

    name = "DJI_20251214155315_0002_D.MP4"
    capture = capture_date_for_set(
        [{"filename_metadata": parse_filename_metadata(name)}],
        f"Mini/{folder_date}/DCIM/DJI_001/DJI_20251214155315_0002",
        [],
    )

    assert capture == {"capture_date": "2025-12-14", "source": "filename"}


def test_mini_conflicting_file_dates_do_not_override_folder_date() -> None:
    """Do not infer one capture date from inconsistent or invalid filename tokens."""

    capture = capture_date_for_set(
        [
            {"filename_metadata": parse_filename_metadata("DJI_20251214155315_0002_D.MP4")},
            {"filename_metadata": parse_filename_metadata("DJI_20251216155315_0002_D.SRT")},
        ],
        "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002",
        [],
    )
    assert capture == {"capture_date": "2025-12-15", "source": "path"}

    invalid = capture_date_for_set(
        [{"filename_metadata": parse_filename_metadata("DJI_20251314155315_0002_D.MP4")}],
        "Mini/2025-12-15/DCIM/DJI_001/DJI_20251314155315_0002",
        [],
    )
    assert invalid == {"capture_date": "2025-12-15", "source": "path"}

    mixed_invalid = capture_date_for_set(
        [
            {"filename_metadata": parse_filename_metadata("DJI_20251214155315_0002_D.MP4")},
            {"filename_metadata": parse_filename_metadata("DJI_20251314155315_0002_D.SRT")},
        ],
        "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002",
        [],
    )
    assert mixed_invalid == {"capture_date": "2025-12-15", "source": "path"}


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


def test_creation_date_keeps_the_pacific_date_of_an_evening_iphone_clip(
    tmp_path: Path,
) -> None:
    """A clip at 17:30 PDT has a UTC CreateDate on the next day, which reads as Pacific."""

    media_path = tmp_path / "IMG_1490.MOV"
    media_path.write_text("placeholder", encoding="utf-8")
    runner = RecordingTextCommandRunner(
        stdout=(
            "SourceFile,CreateDate,CreationDate\n"
            f"{media_path},2026:07:11 00:32:10,2026:07:10 17:30:00-07:00\n"
        )
    )
    metadata = extract_local_embedded_gps_metadata(media_path, runner=runner)
    files = [{"filename_metadata": {}, "embedded_gps_metadata": metadata}]

    assert capture_date_for_set(files, "iphone/IMG_1490", []) == {
        "capture_date": "2026-07-10",
        "source": "embedded_metadata",
    }
