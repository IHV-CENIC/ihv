"""Tests for the generic map-ingestion S3 inventory contracts."""

from __future__ import annotations

from ingestion.storage import s3_media_objects
from ingestion.storage import s3_scanner
from ingestion.storage.s3_media_objects import S3MediaObject


def test_s3_media_object_normalizes_listing_metadata() -> None:
    """Normalize raw S3 metadata without assuming a sorted or unsorted source."""
    media_object = S3MediaObject.from_s3_object(
        bucket="ihv-cenic",
        root_prefix="IHV/SORTED/BLOCKS",
        payload={
            "Key": "IHV/SORTED/BLOCKS/OFFICE/set/file.MP4",
            "Size": 42,
            "LastModified": "2026-03-23T19:14:33+00:00",
            "ETag": '"etag-1"',
        },
    )

    assert media_object == S3MediaObject(
        bucket="ihv-cenic",
        key="IHV/SORTED/BLOCKS/OFFICE/set/file.MP4",
        relative_path="OFFICE/set/file.MP4",
        size=42,
        last_modified="2026-03-23T19:14:33+00:00",
        etag="etag-1",
    )


def test_s3_media_object_contracts_are_not_scanner_exports() -> None:
    """Keep generic inventory contracts out of the sorted scan surface."""
    assert s3_media_objects.__all__ == ["S3MediaObject", "S3ObjectLister"]
    assert "S3MediaObject" not in s3_scanner.__dict__
    assert "S3ObjectLister" not in s3_scanner.__dict__
    assert "SortedMediaObject" not in s3_scanner.__dict__
    assert "ObjectLister" not in s3_scanner.__dict__
