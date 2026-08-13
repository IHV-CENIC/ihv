"""Tests for the canonical map-ingestion filename metadata owner."""

from __future__ import annotations

from map.ingestion import (
    filename_metadata,
    metadata_report_files,
    review_table_base_rows,
    sorted_split_candidate_plan,
    sorted_split_media_assignment,
    split_candidate_evidence,
    unsorted_intake_metadata,
    unsorted_intake_paths,
)
from map.ingestion.filename_metadata import (
    file_order_key,
    filename_metadata_date,
    filename_metadata_timestamp,
    parse_filename_metadata,
)


def test_parse_filename_metadata_extracts_supported_capture_tokens() -> None:
    """Parse every filename hint consumed by report and split-planning owners."""

    assert parse_filename_metadata("DJI_20251003120455_point0383_MS_NIR_D.JPG") == {
        "date_token": "20251003",
        "time_token": "120455",
        "point_index": 383,
        "multispectral_band": "NIR",
        "camera_suffix": "D",
    }


def test_filename_metadata_date_and_timestamp_preserve_report_formats() -> None:
    """Render complete, date-only, missing, and malformed token payloads consistently."""

    assert filename_metadata_date({"date_token": "20251003"}) == "2025-10-03"
    assert filename_metadata_date({}) is None
    assert (
        filename_metadata_timestamp({"date_token": "20251003", "time_token": "120455"})
        == "2025-10-03T12:04:55"
    )
    assert filename_metadata_timestamp({"date_token": "20251003"}) == "2025-10-03"
    assert filename_metadata_timestamp({"date_token": "invalid"}) == ""
    assert filename_metadata_timestamp(None) == ""


def test_file_order_key_uses_capture_tokens_before_source_path() -> None:
    """Order capture records by date, time, point index, then relative path."""

    records = [
        {
            "relative_path": "flight/DJI_0002.JPG",
            "filename_metadata": {
                "date_token": "20251003",
                "time_token": "120455",
                "point_index": 2,
            },
        },
        {
            "relative_path": "flight/DJI_0001.JPG",
            "filename_metadata": {
                "date_token": "20251003",
                "time_token": "120455",
                "point_index": 1,
            },
        },
        {
            "key": "IHV_UPLOAD/flight/unknown.JPG",
            "filename_metadata": {"point_index": "invalid"},
        },
    ]

    assert [file_order_key(record) for record in sorted(records, key=file_order_key)] == [
        ("", "", 0, "IHV_UPLOAD/flight/unknown.JPG"),
        ("20251003", "120455", 1, "flight/DJI_0001.JPG"),
        ("20251003", "120455", 2, "flight/DJI_0002.JPG"),
    ]


def test_filename_metadata_consumers_use_only_the_direct_owner() -> None:
    """Keep the retired parser, renderer, and ordering helpers out of their former modules."""

    assert set(filename_metadata.__all__) == {
        "file_order_key",
        "filename_metadata_date",
        "filename_metadata_timestamp",
        "parse_filename_metadata",
    }
    assert metadata_report_files._parse_filename_metadata is parse_filename_metadata
    assert unsorted_intake_paths.filename_metadata_date is filename_metadata_date
    assert review_table_base_rows._filename_metadata_timestamp is filename_metadata_timestamp
    assert split_candidate_evidence._filename_file_order_key is file_order_key
    assert split_candidate_evidence._filename_metadata_timestamp is filename_metadata_timestamp
    assert sorted_split_media_assignment._filename_file_order_key is file_order_key

    assert "filename_metadata" not in metadata_report_files.__dict__
    assert "date_from_filename_metadata" not in unsorted_intake_metadata.__dict__
    assert "_filename_timestamp" not in review_table_base_rows.__dict__
    assert "_file_order_key" not in split_candidate_evidence.__dict__
    assert "_filename_timestamp" not in split_candidate_evidence.__dict__
    assert "_file_order_key" not in sorted_split_candidate_plan.__dict__
    assert "_filename_file_order_key" not in sorted_split_candidate_plan.__dict__
    assert "_file_order_key" not in sorted_split_media_assignment.__dict__
