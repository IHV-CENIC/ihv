"""Tests for unsorted embedded GPS coordinator and record owners."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ingestion.media.altitude_samples import AltitudeSample
from ingestion.intake import unsorted_embedded_gps
from ingestion.intake import unsorted_embedded_gps_records
from ingestion.intake.unsorted_embedded_gps import (
    UnsortedEmbeddedGpsSettings,
    add_embedded_gps_metadata,
)


def _media_file_record() -> dict[str, Any]:
    """Build one mutable unsorted media file record for coordinator tests."""
    return {
        "etag": "etag-1",
        "extension": ".jpg",
        "key": "IHV_UPLOAD/_unsorted/Mini/set/DJI_0001.JPG",
        "last_modified": "2026-06-24T12:00:00+00:00",
        "role": "media",
        "size": 100,
    }


def _extraction_settings(
    *,
    cache_root: str | Path | None = None,
    max_files: int = 1,
    max_media_bytes: int = 0,
    sample_every: int = 1,
) -> UnsortedEmbeddedGpsSettings:
    """Build focused extraction settings for coordinator tests."""
    return UnsortedEmbeddedGpsSettings(
        endpoint_url=None,
        max_points=12,
        max_files=max_files,
        max_media_bytes=max_media_bytes,
        sample_every=sample_every,
        cache_root=cache_root,
    )


def test_add_embedded_gps_metadata_reuses_unsorted_cache(tmp_path: Path) -> None:
    """Unsorted embedded GPS extraction should reuse cached object metadata."""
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
        settings=_extraction_settings(cache_root=tmp_path),
        embedded_gps_loader=first_loader,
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
        settings=_extraction_settings(cache_root=tmp_path, max_media_bytes=1),
        embedded_gps_loader=unexpected_loader,
    )

    assert second_files[0]["embedded_gps_metadata"] == first_files[0]["embedded_gps_metadata"]


def test_add_embedded_gps_metadata_batches_uncached_eligible_records() -> None:
    """Batch extraction receives only capped eligible media in stable order."""
    first = _media_file_record()
    second = _media_file_record() | {
        "etag": "etag-2",
        "key": "IHV_UPLOAD/_unsorted/Mini/set/DJI_0002.JPG",
    }
    ignored = _media_file_record() | {
        "extension": ".txt",
        "key": "IHV_UPLOAD/_unsorted/Mini/set/notes.txt",
        "role": "sidecar",
    }
    batch_calls: list[list[str]] = []

    def unexpected_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, object]:
        raise AssertionError("multiple uncached media should use the batch loader")

    def batch_loader(
        bucket: str,
        keys: list[str],
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, dict[str, object]]:
        assert bucket == "ihv-cenic"
        assert endpoint_url is None
        assert max_points == 12
        batch_calls.append(keys)
        return {key: {"points": [(-122.4, 38.5)], "altitude_samples": []} for key in keys}

    files = [ignored, first, second]
    add_embedded_gps_metadata(
        "ihv-cenic",
        files,
        settings=_extraction_settings(max_files=2),
        embedded_gps_loader=unexpected_loader,
        embedded_gps_batch_loader=batch_loader,
    )

    assert batch_calls == [[first["key"], second["key"]]]
    assert "embedded_gps_metadata" not in ignored
    assert first["embedded_gps_metadata"]["point_count"] == 1
    assert second["embedded_gps_metadata"]["point_count"] == 1


def test_record_owner_marks_only_supported_media_as_sidecar_satisfied() -> None:
    """Sidecar skip projection remains with the direct file-record owner."""
    media = _media_file_record()
    unsupported = _media_file_record() | {"extension": ".txt"}

    unsorted_embedded_gps_records.mark_embedded_gps_skipped_for_sidecars(
        [media, unsupported],
        sample_every=5,
    )

    assert media["embedded_gps_metadata"]["sample_every"] == 5
    assert "sidecar GPS points were parsed" in media["embedded_gps_metadata"]["reason"]
    assert "embedded_gps_metadata" not in unsupported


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
        settings=_extraction_settings(max_media_bytes=100, sample_every=5),
        embedded_gps_loader=unexpected_loader,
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
        "UnsortedEmbeddedGpsSettings",
        "add_embedded_gps_metadata",
    }
    assert set(unsorted_embedded_gps_records.__all__) == {
        "eligible_embedded_gps_media",
        "extracted_embedded_gps_metadata",
        "mark_embedded_gps_skipped_for_sidecars",
        "oversized_embedded_gps_metadata",
    }


def test_batch_failure_preserves_completed_metadata_for_retry(tmp_path: Path) -> None:
    """A later failed batch must not discard completed object cache entries."""
    import pytest

    files = [
        _media_file_record() | {"key": f"IHV_UPLOAD/_unsorted/Mini/set/{index}.JPG"}
        for index in range(130)
    ]
    calls: list[list[str]] = []

    def batch_loader(bucket, keys, endpoint_url, max_points):
        calls.append(keys)
        assert len(keys) <= 64
        if len(calls) == 2:
            raise RuntimeError("interrupted batch")
        return {key: {"points": [(-122.4, 38.5)], "altitude_samples": []} for key in keys}

    def unexpected_loader(*args):
        raise AssertionError("batch loader expected")

    settings = _extraction_settings(cache_root=tmp_path, max_files=0)
    with pytest.raises(RuntimeError, match="interrupted batch"):
        add_embedded_gps_metadata(
            "ihv-cenic",
            files,
            settings=settings,
            embedded_gps_loader=unexpected_loader,
            embedded_gps_batch_loader=batch_loader,
        )
    assert len(list(tmp_path.glob("unsorted/*/*.json"))) == 64
    retry_files = [
        {k: v for k, v in item.items() if k != "embedded_gps_metadata"} for item in files
    ]
    calls.clear()

    def retry_loader(bucket, keys, endpoint_url, max_points):
        calls.append(keys)
        assert len(keys) <= 64
        return {key: {"points": [(-122.4, 38.5)], "altitude_samples": []} for key in keys}

    add_embedded_gps_metadata(
        "ihv-cenic",
        retry_files,
        settings=settings,
        embedded_gps_loader=unexpected_loader,
        embedded_gps_batch_loader=retry_loader,
    )
    assert [key for batch in calls for key in batch] == [item["key"] for item in files[64:]]
    assert all(item["embedded_gps_metadata"]["point_count"] == 1 for item in retry_files)
