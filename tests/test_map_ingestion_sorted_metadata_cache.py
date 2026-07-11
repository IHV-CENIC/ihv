"""Tests for sorted-media metadata report cache behavior."""

from __future__ import annotations

from pathlib import Path

from map.ingestion import sorted_embedded_gps_cache, sorted_set_report_cache
from map.ingestion.metadata_report import (
    MetadataReportOptions,
    build_sorted_media_metadata_report,
    build_sorted_media_metadata_report_for_set,
)
from map.ingestion.s3_scanner import SortedMediaObject
from map.ingestion.sorted_embedded_gps_cache import (
    SORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION,
    sorted_embedded_gps_cache_path,
)
from map.ingestion.sorted_set_report_cache import (
    SORTED_SET_REPORT_CACHE_SCHEMA_VERSION,
    sorted_set_report_cache_path,
)
from tests.map_ingestion_unsorted_report_support import h4_block_polygons


def test_sorted_cache_paths_support_s3_roots() -> None:
    """Sorted set and embedded GPS caches should support object-storage roots."""

    assert SORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION == 5
    assert SORTED_SET_REPORT_CACHE_SCHEMA_VERSION == 9

    object_record = SortedMediaObject(
        bucket="ihv-cenic",
        key=(
            "IHV_UPLOAD/_sorted_data/BLOCKS/H4/2026-03-25/m3m/DJI_001/"
            "DJI_20260325150238_0001_D.JPG"
        ),
        relative_path=(
            "H4/2026-03-25/m3m/DJI_001/"
            "DJI_20260325150238_0001_D.JPG"
        ),
        size=30,
        last_modified="2026-06-23T00:00:00+00:00",
        etag='"etag-image"',
    )
    options = MetadataReportOptions(
        set_report_cache_root="s3://ihv-cenic/cache/sorted-set-reports",
    )

    set_path = sorted_set_report_cache_path(
        options,
        "ihv-cenic",
        "IHV_UPLOAD/_sorted_data/BLOCKS",
        "H4/2026-03-25/m3m/DJI_001",
        [object_record],
    )
    embedded_path = sorted_embedded_gps_cache_path(
        "s3://ihv-cenic/cache/embedded-gps",
        "ihv-cenic",
        object_record.__dict__,
    )

    assert isinstance(set_path, str)
    assert set_path.startswith("s3://ihv-cenic/cache/sorted-set-reports/")
    assert set_path.endswith(".json")
    assert isinstance(embedded_path, str)
    assert embedded_path.startswith("s3://ihv-cenic/cache/embedded-gps/")
    assert embedded_path.endswith(".json")


def test_sorted_embedded_gps_cache_exposes_only_cache_operations() -> None:
    """The sorted cache should not re-export artifact-writer implementation helpers."""

    assert "ArtifactLocation" not in sorted_embedded_gps_cache.__dict__
    assert "is_s3_uri" not in sorted_embedded_gps_cache.__dict__
    assert "join_artifact_uri" not in sorted_embedded_gps_cache.__dict__
    assert "read_json_report" not in sorted_embedded_gps_cache.__dict__
    assert "write_json_report" not in sorted_embedded_gps_cache.__dict__
    assert set(sorted_embedded_gps_cache.__all__) == {
        "SORTED_EMBEDDED_GPS_CACHE_SCHEMA_VERSION",
        "cached_sorted_embedded_gps_metadata",
        "sorted_embedded_gps_cache_path",
        "write_sorted_embedded_gps_cache",
    }


def test_sorted_set_report_cache_exposes_only_cache_operations() -> None:
    """The sorted set cache should not re-export artifact-writer helpers."""

    assert "ArtifactLocation" not in sorted_set_report_cache.__dict__
    assert "is_s3_uri" not in sorted_set_report_cache.__dict__
    assert "join_artifact_uri" not in sorted_set_report_cache.__dict__
    assert "read_json_report" not in sorted_set_report_cache.__dict__
    assert "write_json_report" not in sorted_set_report_cache.__dict__
    assert set(sorted_set_report_cache.__all__) == {
        "SORTED_SET_REPORT_CACHE_SCHEMA_VERSION",
        "SortedSetReportCacheOptions",
        "cached_sorted_set_metadata_report",
        "sorted_set_report_cache_path",
        "sorted_set_report_signature_payload",
        "write_sorted_set_metadata_report_cache",
    }


def test_build_sorted_media_metadata_report_reuses_embedded_gps_cache(
    tmp_path: Path,
) -> None:
    """Embedded GPS extraction should be cached by immutable S3 object identity."""

    image_key = (
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/2026-03-25/m3m/DJI_001/"
        "DJI_20260325150238_0001_D.JPG"
    )
    cache_root = tmp_path / "embedded-gps-cache"
    seen_embedded_keys: list[str] = []

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [{"Key": image_key, "Size": 30, "ETag": '"etag-image"'}]

    def fake_embedded_gps_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> list[tuple[float, float]]:
        seen_embedded_keys.append(key)
        return [(-122.4001, 38.5001)]

    def unexpected_embedded_gps_loader(*_args: object) -> list[tuple[float, float]]:
        raise AssertionError("embedded GPS loader should not run on cache hit")

    options = MetadataReportOptions(
        parse_embedded_gps_content=True,
        embedded_gps_cache_root=str(cache_root),
    )

    first_report = build_sorted_media_metadata_report(
        options,
        object_lister=fake_lister,
        embedded_gps_loader=fake_embedded_gps_loader,
        block_polygons=h4_block_polygons(),
    )
    second_report = build_sorted_media_metadata_report(
        options,
        object_lister=fake_lister,
        embedded_gps_loader=unexpected_embedded_gps_loader,
        block_polygons=h4_block_polygons(),
    )

    first_file = first_report["files"][0]
    second_file = second_report["files"][0]
    assert seen_embedded_keys == [image_key]
    assert first_file["embedded_gps_metadata"]["cache_status"] == "miss"
    assert second_file["embedded_gps_metadata"]["cache_status"] == "hit"
    assert second_file["embedded_gps_metadata"]["points"] == [[-122.4001, 38.5001]]
    assert len(list(cache_root.rglob("*.json"))) == 1


def test_sorted_media_metadata_report_for_set_reuses_set_report_cache(
    tmp_path: Path,
) -> None:
    """Unchanged per-set inventories should reuse the cached partial report."""

    image_key = (
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/2026-03-25/m3m/DJI_001/"
        "DJI_20260325150238_0001_D.JPG"
    )
    cache_root = tmp_path / "set-report-cache"
    seen_embedded_keys: list[str] = []

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [{"Key": image_key, "Size": 30, "ETag": '"etag-image"'}]

    def fake_embedded_gps_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> list[tuple[float, float]]:
        seen_embedded_keys.append(key)
        return [(-122.4001, 38.5001)]

    def unexpected_embedded_gps_loader(*_args: object) -> list[tuple[float, float]]:
        raise AssertionError("embedded GPS loader should not run on set cache hit")

    options = MetadataReportOptions(
        parse_embedded_gps_content=True,
        set_report_cache_root=str(cache_root),
    )

    first_report = build_sorted_media_metadata_report_for_set(
        "H4/2026-03-25/m3m/DJI_001",
        options,
        object_lister=fake_lister,
        embedded_gps_loader=fake_embedded_gps_loader,
        block_polygons=h4_block_polygons(),
    )
    second_report = build_sorted_media_metadata_report_for_set(
        "H4/2026-03-25/m3m/DJI_001",
        options,
        object_lister=fake_lister,
        embedded_gps_loader=unexpected_embedded_gps_loader,
        block_polygons=h4_block_polygons(),
    )

    assert seen_embedded_keys == [image_key]
    assert second_report == first_report
    assert len(list(cache_root.glob("*.json"))) == 1
