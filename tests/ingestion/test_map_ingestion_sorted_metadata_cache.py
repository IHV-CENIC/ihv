"""Tests for sorted-media metadata report cache behavior."""

from __future__ import annotations

from pathlib import Path

from ingestion.sorting.metadata_report import set_cache as sorted_set_report_cache
from ingestion.media.media_set_record_options import MediaInspectionReaders
from ingestion.sorting.metadata_report.report import build_sorted_media_metadata_report
from ingestion.sorting.metadata_report.options import MetadataReportOptions
from ingestion.storage.s3_media_objects import S3MediaObject
from ingestion.sorting.metadata_report.fanout import (
    build_sorted_media_metadata_report_for_set,
)
from ingestion.sorting.metadata_report.set_cache import (
    SORTED_SET_REPORT_CACHE_SCHEMA_VERSION,
    SortedSetReportCache,
)
from tests.support.block_polygon_test_support import h4_block_polygons
from tests.support.map_ingestion_unsorted_report_support import (
    recording_embedded_gps_loader,
)


def test_sorted_set_report_cache_path_supports_s3_roots() -> None:
    """Sorted set report cache paths should support object-storage roots."""

    assert SORTED_SET_REPORT_CACHE_SCHEMA_VERSION == 19

    object_record = S3MediaObject(
        bucket="ihv-cenic",
        key=("IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.JPG"),
        relative_path=("H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.JPG"),
        size=30,
        last_modified="2026-06-23T00:00:00+00:00",
        etag='"etag-image"',
    )
    options = MetadataReportOptions(
        set_report_cache_root="s3://ihv-cenic/cache/sorted-set-reports",
    )

    set_path = SortedSetReportCache(
        options,
        "ihv-cenic",
        "IHV/SORTED/BLOCKS",
        "H4/2026-03-25/m3m/DJI_001",
        [object_record],
    ).path()
    assert isinstance(set_path, str)
    assert set_path.startswith("s3://ihv-cenic/cache/sorted-set-reports/")
    assert set_path.endswith(".json")


def test_sorted_set_report_cache_tracks_postgis_boundary_revision(tmp_path: Path) -> None:
    """A live boundary-table change invalidates otherwise identical set cache keys."""

    object_record = S3MediaObject(
        bucket="ihv-cenic",
        key="IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_001/file.JPG",
        relative_path="H4/2026-03-25/m3m/DJI_001/file.JPG",
        size=30,
        last_modified="2026-06-23T00:00:00+00:00",
        etag='"etag-image"',
    )
    options = MetadataReportOptions(set_report_cache_root=str(tmp_path))
    first = SortedSetReportCache(
        options,
        "ihv-cenic",
        "IHV/SORTED/BLOCKS",
        "H4/2026-03-25/m3m/DJI_001",
        [object_record],
        boundary_revision="revision-one",
    ).path()
    second = SortedSetReportCache(
        options,
        "ihv-cenic",
        "IHV/SORTED/BLOCKS",
        "H4/2026-03-25/m3m/DJI_001",
        [object_record],
        boundary_revision="revision-two",
    ).path()

    assert first != second


def test_sorted_set_report_cache_exposes_only_cache_operations() -> None:
    """The sorted set cache should not re-export artifact-writer helpers."""

    assert "ArtifactLocation" not in sorted_set_report_cache.__dict__
    assert "is_s3_uri" not in sorted_set_report_cache.__dict__
    assert "join_artifact_uri" not in sorted_set_report_cache.__dict__
    assert "read_json_report" not in sorted_set_report_cache.__dict__
    assert "read_optional_json_report" not in sorted_set_report_cache.__dict__
    assert "write_json_report" not in sorted_set_report_cache.__dict__
    assert "write_optional_json_report" not in sorted_set_report_cache.__dict__
    assert set(sorted_set_report_cache.__all__) == {
        "SORTED_SET_REPORT_CACHE_SCHEMA_VERSION",
        "SortedSetReportCache",
    }


def test_build_sorted_media_metadata_report_reuses_embedded_gps_cache(
    tmp_path: Path,
) -> None:
    """Embedded GPS extraction should be cached by immutable S3 object identity."""

    image_key = "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.JPG"
    cache_root = tmp_path / "embedded-gps-cache"
    seen_embedded_keys: list[str] = []

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [{"Key": image_key, "Size": 30, "ETag": '"etag-image"'}]

    def unexpected_embedded_gps_loader(*_args: object) -> dict[str, object]:
        raise AssertionError("embedded GPS loader should not run on cache hit")

    options = MetadataReportOptions(
        parse_embedded_gps_content=True,
        embedded_gps_cache_root=str(cache_root),
    )

    first_report = build_sorted_media_metadata_report(
        options,
        object_lister=fake_lister,
        readers=MediaInspectionReaders(
            embedded_gps_loader=recording_embedded_gps_loader(seen_embedded_keys)
        ),
        block_polygons=h4_block_polygons(),
    )
    second_report = build_sorted_media_metadata_report(
        options,
        object_lister=fake_lister,
        readers=MediaInspectionReaders(embedded_gps_loader=unexpected_embedded_gps_loader),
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

    image_key = "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.JPG"
    cache_root = tmp_path / "set-report-cache"
    seen_embedded_keys: list[str] = []

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [{"Key": image_key, "Size": 30, "ETag": '"etag-image"'}]

    def unexpected_embedded_gps_loader(*_args: object) -> dict[str, object]:
        raise AssertionError("embedded GPS loader should not run on set cache hit")

    options = MetadataReportOptions(
        parse_embedded_gps_content=True,
        set_report_cache_root=str(cache_root),
    )

    first_report = build_sorted_media_metadata_report_for_set(
        "H4/2026-03-25/m3m/DJI_001",
        options,
        object_lister=fake_lister,
        readers=MediaInspectionReaders(
            embedded_gps_loader=recording_embedded_gps_loader(seen_embedded_keys)
        ),
        block_polygons=h4_block_polygons(),
    )
    second_report = build_sorted_media_metadata_report_for_set(
        "H4/2026-03-25/m3m/DJI_001",
        options,
        object_lister=fake_lister,
        readers=MediaInspectionReaders(embedded_gps_loader=unexpected_embedded_gps_loader),
        block_polygons=h4_block_polygons(),
    )

    assert seen_embedded_keys == [image_key]
    assert second_report == first_report
    assert len(list(cache_root.glob("*.json"))) == 1
