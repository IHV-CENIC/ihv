"""Tests for optional per-set unsorted-intake report caching."""

from __future__ import annotations

from pathlib import Path

from ingestion.intake import unsorted_set_report_cache
from ingestion.storage.s3_media_objects import S3MediaObject
from ingestion.intake.unsorted_intake_options import UnsortedIntakeOptions
from ingestion.intake.unsorted_set_report_cache import (
    UNSORTED_SET_REPORT_CACHE_SCHEMA_VERSION,
    unsorted_set_report_cache_path,
)


def _object() -> S3MediaObject:
    """Build one stable object identity for cache-path tests."""

    return S3MediaObject(
        bucket="ihv-cenic",
        key="IHV_UPLOAD/_unsorted/Mini/2025-12-15/DCIM/DJI_001/file.SRT",
        relative_path="Mini/2025-12-15/DCIM/DJI_001/file.SRT",
        size=123,
        last_modified="2026-06-23T00:00:00+00:00",
        etag="etag",
    )


def test_unsorted_set_report_cache_schema_tracks_capture_date_scope(
    tmp_path: Path,
) -> None:
    """Capture-date GPS scope must invalidate older per-set reports."""

    assert UNSORTED_SET_REPORT_CACHE_SCHEMA_VERSION == 26
    cache_path = unsorted_set_report_cache_path(
        UnsortedIntakeOptions(set_report_cache_root=str(tmp_path)),
        "Mini/2025-12-15/DCIM/DJI_001",
        [_object()],
    )

    assert cache_path is not None
    assert cache_path.parent.parent == tmp_path


def test_unsorted_set_report_cache_path_supports_s3_roots() -> None:
    """Per-set cache paths should support object-storage roots."""

    cache_path = unsorted_set_report_cache_path(
        UnsortedIntakeOptions(set_report_cache_root="s3://ihv-cenic/cache"),
        "Mini/2025-12-15/DCIM/DJI_001",
        [_object()],
    )

    assert isinstance(cache_path, str)
    assert cache_path.startswith("s3://ihv-cenic/cache/")
    assert cache_path.endswith(".json")


def test_unsorted_set_report_cache_tracks_postgis_boundary_revision(tmp_path: Path) -> None:
    """A live boundary-table change invalidates otherwise identical set cache keys."""

    options = UnsortedIntakeOptions(set_report_cache_root=str(tmp_path))
    first = unsorted_set_report_cache_path(
        options,
        "Mini/2025-12-15/DCIM/DJI_001",
        [_object()],
        boundary_revision="revision-one",
    )
    second = unsorted_set_report_cache_path(
        options,
        "Mini/2025-12-15/DCIM/DJI_001",
        [_object()],
        boundary_revision="revision-two",
    )

    assert first != second


def test_unsorted_set_report_cache_exposes_only_cache_identity() -> None:
    """The unsorted cache owner exposes identity without transport facades."""

    assert "ArtifactLocation" not in unsorted_set_report_cache.__dict__
    assert "is_s3_uri" not in unsorted_set_report_cache.__dict__
    assert "join_artifact_uri" not in unsorted_set_report_cache.__dict__
    assert "read_json_report" not in unsorted_set_report_cache.__dict__
    assert "read_optional_json_report" not in unsorted_set_report_cache.__dict__
    assert "write_json_report" not in unsorted_set_report_cache.__dict__
    assert "write_optional_json_report" not in unsorted_set_report_cache.__dict__
    assert "read_unsorted_set_report_cache" not in unsorted_set_report_cache.__dict__
    assert "write_unsorted_set_report_cache" not in unsorted_set_report_cache.__dict__
    assert set(unsorted_set_report_cache.__all__) == {
        "UNSORTED_SET_REPORT_CACHE_SCHEMA_VERSION",
        "UnsortedSetReportCacheOptions",
        "unsorted_set_report_cache_path",
    }
