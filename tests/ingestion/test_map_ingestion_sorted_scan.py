"""Tests for sorted-media S3 scanning and path parsing helpers."""

from __future__ import annotations

from pathlib import Path

from ingestion.storage import s3_scanner
from ingestion.contracts import sorted_media_scan_contracts
from ingestion.storage.s3_scanner import scan_sorted_media
from ingestion.contracts.sorted_media_scan_contracts import (
    DEFAULT_SORTED_MEDIA_URI,
)
from ingestion.storage.sorted_paths import parse_sorted_set_path


def test_sorted_media_scanner_default_uses_only_the_canonical_prefix() -> None:
    """A fresh scan cannot silently return to the retired sorted-media tree."""

    assert DEFAULT_SORTED_MEDIA_URI == "s3://ihv-cenic/IHV/SORTED/BLOCKS/"
    assert "IHV_UPLOAD/_sorted_data" not in Path(
        sorted_media_scan_contracts.__file__
    ).read_text(encoding="utf-8")


def test_scan_sorted_media_groups_objects_by_parent_prefix() -> None:
    """Scan sorted S3 objects into parent-prefix groups for later dataset parsing."""

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        """Return a mixed sorted-object listing spanning two dataset prefixes."""
        assert bucket == "ihv-cenic"
        assert prefix == "IHV/SORTED/BLOCKS"
        assert endpoint_url == "https://s3-west.nrp-nautilus.io"
        return [
            {
                "Key": (
                    "IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/"
                    "DJI_202510031127_003/DJI_20251003120447_0382_MS_NIR.TIF"
                ),
                "Size": 10,
                "LastModified": "2026-02-27T20:09:47+00:00",
                "ETag": '"etag-1"',
            },
            {
                "Key": (
                    "IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/"
                    "DJI_202510031127_003/DJI_20251003120455_0383_D.JPG"
                ),
                "Size": 20,
                "LastModified": "2026-02-27T20:09:52+00:00",
                "ETag": '"etag-2"',
            },
            {
                "Key": (
                    "IHV/SORTED/BLOCKS/OFFICE/"
                    "DJI_202512171652_016 office circling/"
                    "DJI_20251217165804_0001_D_point0.MP4"
                ),
                "Size": 30,
                "LastModified": "2026-03-23T19:14:33+00:00",
                "ETag": '"etag-3"',
            },
            {
                "Key": "IHV/SORTED/BLOCKS/.gitkeep",
                "Size": 0,
                "LastModified": "2026-02-26T21:23:36+00:00",
                "ETag": '"etag-4"',
            },
            {
                "Key": (
                    "IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/"
                    "DJI_202510031127_003/._DJI_20251003120455_0383_D.JPG"
                ),
                "Size": 82,
                "LastModified": "2026-02-27T20:09:53+00:00",
                "ETag": '"etag-appledouble"',
            },
        ]

    scan = scan_sorted_media(
        "s3://ihv-cenic/IHV/SORTED/BLOCKS/",
        endpoint_url="https://s3-west.nrp-nautilus.io",
        object_lister=fake_lister,
    )

    assert scan.object_count == 3
    assert scan.total_size == 60
    assert scan.set_count == 2
    assert [item.relative_set_path for item in scan.sets] == [
        "CREEK/2025-10-03/m3m/DJI_202510031127_003",
        "OFFICE/DJI_202512171652_016 office circling",
    ]
    assert scan.sets[0].object_count == 2
    assert scan.sets[0].total_size == 30
    assert scan.sets[0].latest_modified == "2026-02-27T20:09:52+00:00"


def test_parse_sorted_set_path_with_root_relative_block_prefix() -> None:
    """Parse the current root-relative block/date/source/set sorted-prefix shape."""
    parts = parse_sorted_set_path("Cd/2025-12-13/m3m/DJI_202512131614_003 Cd")

    assert parts.block_id == "Cd"
    assert parts.capture_date == "2025-12-13"
    assert parts.source == "m3m"
    assert parts.set_name == "DJI_202512131614_003 Cd"
    assert parts.review_notes == ()


def test_parse_sorted_set_path_without_blocks_prefix() -> None:
    """Parse root-relative sorted paths that start directly with block/date/source."""
    parts = parse_sorted_set_path("CREEK/2025-10-03/m3m/DJI_202510031127_003")

    assert parts.block_id == "CREEK"
    assert parts.capture_date == "2025-10-03"
    assert parts.source == "m3m"
    assert parts.set_name == "DJI_202510031127_003"


def test_s3_scanner_does_not_reexport_grouping_or_value_helpers() -> None:
    """The effectful scanner should not re-export contracts or helper implementations."""

    assert "group_items_by_key" not in s3_scanner.__dict__
    assert "latest_timestamp" not in s3_scanner.__dict__
    assert "parse_s3_uri" not in s3_scanner.__dict__
    assert "DEFAULT_SAMPLE_LIMIT" not in s3_scanner.__dict__
    assert "DEFAULT_SORTED_MEDIA_URI" not in s3_scanner.__dict__
    assert "Iterable" not in s3_scanner.__dict__
    assert "SortedMediaScan" not in s3_scanner.__dict__
    assert "SortedMediaSet" not in s3_scanner.__dict__
    assert set(s3_scanner.__all__) == {"scan_sorted_media"}
    assert set(sorted_media_scan_contracts.__all__) == {
        "DEFAULT_SORTED_MEDIA_URI",
        "SortedMediaScan",
        "SortedMediaSet",
    }
    assert "dataclass" not in sorted_media_scan_contracts.__dict__
