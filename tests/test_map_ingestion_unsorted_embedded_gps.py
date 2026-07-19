"""Tests for unsorted embedded GPS attachment helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from map.ingestion.altitude_samples import AltitudeSample
from map.ingestion import unsorted_embedded_gps
from map.ingestion import unsorted_embedded_gps_cache
from map.ingestion.unsorted_embedded_gps_cache import (
    UNSORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION,
)
from map.ingestion.unsorted_embedded_gps import (
    add_embedded_gps_metadata,
)


def _media_file_record() -> dict[str, Any]:
    """Build one mutable unsorted media file record for cache tests."""

    return {
        "etag": "etag-1",
        "extension": ".jpg",
        "key": "IHV_UPLOAD/_unsorted/Mini/set/DJI_0001.JPG",
        "last_modified": "2026-06-24T12:00:00+00:00",
        "role": "media",
        "size": 100,
    }


def test_unsorted_embedded_gps_cache_exposes_only_cache_operations() -> None:
    """The unsorted cache should not re-export artifact-writer implementation helpers."""

    assert "ArtifactLocation" not in unsorted_embedded_gps_cache.__dict__
    assert "is_s3_uri" not in unsorted_embedded_gps_cache.__dict__
    assert "join_artifact_uri" not in unsorted_embedded_gps_cache.__dict__
    assert "read_json_report" not in unsorted_embedded_gps_cache.__dict__
    assert "write_json_report" not in unsorted_embedded_gps_cache.__dict__
    assert set(unsorted_embedded_gps_cache.__all__) == {
        "UNSORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION",
        "cached_unsorted_embedded_gps_metadata",
        "unsorted_embedded_gps_cache_path",
        "write_unsorted_embedded_gps_cache",
    }


def test_add_embedded_gps_metadata_reuses_unsorted_cache(tmp_path: Path) -> None:
    """Unsorted embedded GPS extraction should reuse cached object metadata."""

    assert UNSORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION == 6

    first_files = [_media_file_record()]
    loader_calls: list[str] = []

    def first_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, object]:
        loader_calls.append(key)
        assert bucket == "ihv-cenic"
        assert endpoint_url is None
        assert max_points == 12
        return {"points": [(-122.4001, 38.5001)], "altitude_samples": [AltitudeSample(34.25)]}

    add_embedded_gps_metadata(
        "ihv-cenic",
        first_files,
        endpoint_url=None,
        max_points=12,
        max_files=1,
        max_media_bytes=0,
        embedded_gps_loader=first_loader,
        sample_every=1,
        cache_root=tmp_path,
    )

    assert loader_calls == ["IHV_UPLOAD/_unsorted/Mini/set/DJI_0001.JPG"]
    assert first_files[0]["embedded_gps_metadata"]["point_count"] == 1
    assert len(list(tmp_path.glob("unsorted/*/*.json"))) == 1

    second_files = [_media_file_record()]

    def unexpected_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, object]:
        raise AssertionError("cached unsorted embedded GPS metadata was not reused")

    add_embedded_gps_metadata(
        "ihv-cenic",
        second_files,
        endpoint_url=None,
        max_points=12,
        max_files=1,
        max_media_bytes=0,
        embedded_gps_loader=unexpected_loader,
        sample_every=1,
        cache_root=tmp_path,
    )

    assert second_files[0]["embedded_gps_metadata"] == first_files[0]["embedded_gps_metadata"]


def test_add_embedded_gps_metadata_records_size_skip() -> None:
    """Oversized media should get an explanatory skipped metadata payload."""

    files = [_media_file_record() | {"size": 10_000}]

    def unexpected_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, object]:
        raise AssertionError("oversized media should not be loaded")

    add_embedded_gps_metadata(
        "ihv-cenic",
        files,
        endpoint_url=None,
        max_points=12,
        max_files=1,
        max_media_bytes=100,
        embedded_gps_loader=unexpected_loader,
        sample_every=5,
        cache_root=None,
    )

    metadata = files[0]["embedded_gps_metadata"]
    assert metadata["parsed"] is False
    assert metadata["sample_every"] == 5
    assert metadata["reason"] == (
        "skipped embedded GPS extraction because media size exceeds "
        "max_embedded_gps_media_bytes"
    )


def test_unsorted_embedded_gps_exposes_only_orchestration_operations() -> None:
    """The unsorted coordinator should not re-export canonical GPS/cache helpers."""

    assert "EmbeddedGpsLoader" not in unsorted_embedded_gps.__dict__
    assert "EmbeddedGpsBatchLoader" not in unsorted_embedded_gps.__dict__
    assert "media_supports_embedded_gps" not in unsorted_embedded_gps.__dict__
    assert "cached_unsorted_embedded_gps_metadata" not in unsorted_embedded_gps.__dict__
    assert set(unsorted_embedded_gps.__all__) == {
        "add_embedded_gps_metadata",
        "mark_embedded_gps_skipped_for_sidecars",
    }
