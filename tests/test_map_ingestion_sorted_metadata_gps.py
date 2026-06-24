"""Tests for sorted-media metadata GPS extraction and cache behavior."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from map.ingestion.metadata_report import (
    MetadataReportOptions,
    build_sorted_media_metadata_report,
    build_sorted_media_metadata_report_for_set,
)
from map.ingestion.s3_scanner import SortedMediaObject
from map.ingestion.sorted_embedded_gps import sorted_embedded_gps_cache_path
from map.ingestion.sorted_set_report_cache import sorted_set_report_cache_path
from tests.map_ingestion_unsorted_report_support import h4_block_polygons


def test_sorted_cache_paths_support_s3_roots() -> None:
    """Sorted set and embedded GPS caches should support object-storage roots."""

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


def test_build_sorted_media_metadata_report_uses_embedded_gps_fallback() -> None:
    """Sorted reports use embedded GPS when sidecars provide no points."""

    video_key = (
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/2026-01-07/i360/Camera01/"
        "VID_20260107_120100_00_022.insv"
    )

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [{"Key": video_key, "Size": 30, "ETag": '"etag-video"'}]

    def fake_embedded_gps_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> list[tuple[float, float]]:
        assert key == video_key
        return [(-122.4001, 38.5001)]

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(
            parse_sidecar_content=True,
            parse_embedded_gps_content=True,
            max_embedded_gps_files_per_set=1,
            max_embedded_gps_sets=1,
            max_embedded_gps_media_bytes=100,
        ),
        object_lister=fake_lister,
        embedded_gps_loader=fake_embedded_gps_loader,
        block_polygons=h4_block_polygons(),
    )

    sorted_set = report["set_validation"]["sets"][0]
    extracted = sorted_set["extracted_metadata"]
    assert sorted_set["status"] == "ready"
    assert extracted["embedded_gps_summary"]["point_count"] == 1
    assert extracted["spatial_assignment"]["block_id"] == "H4"
    assert extracted["capture_geometry"]["geometry_source"] == "embedded_gps"


def test_build_sorted_media_metadata_report_skips_embedded_gps_with_sidecars() -> None:
    """Sidecar GPS should avoid redundant embedded media downloads by default."""

    sorted_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS"
    image_key = f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.JPG"
    sidecar_key = f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.SRT"

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {"Key": image_key, "Size": 30, "ETag": '"etag-image"'},
            {"Key": sidecar_key, "Size": 10, "ETag": '"etag-sidecar"'},
        ]

    def fake_sidecar_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_bytes: int,
    ) -> str:
        return "[latitude: 38.5001] [longitude: -122.4001]\n"

    def unexpected_embedded_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> list[tuple[float, float]]:
        raise AssertionError("embedded GPS loader should not run when sidecar GPS exists")

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(
            parse_sidecar_content=True,
            parse_embedded_gps_content=True,
        ),
        object_lister=fake_lister,
        sidecar_loader=fake_sidecar_loader,
        embedded_gps_loader=unexpected_embedded_loader,
        block_polygons=h4_block_polygons(),
    )

    files = {item["key"]: item for item in report["files"]}
    extracted = report["set_validation"]["sets"][0]["extracted_metadata"]
    assert files[image_key]["embedded_gps_metadata"] == {
        "parsed": False,
        "point_count": 0,
        "first_point": None,
        "last_point": None,
        "reason": (
            "skipped embedded GPS extraction because sidecar GPS points are authoritative"
        ),
        "media_type": "image",
        "sample_every": 1,
    }
    assert extracted["sidecar_gps_summary"]["point_count"] == 1
    assert extracted["embedded_gps_summary"] == {
        "media_file_count": 1,
        "parsed_media_file_count": 0,
        "point_count": 0,
        "first_point": None,
        "last_point": None,
    }
    assert extracted["coordinate_summary"]["source_point_counts"] == {
        "embedded_gps": 0,
        "sidecar_gps": 1,
    }


def test_build_sorted_media_metadata_report_processes_all_embedded_media() -> None:
    """Sorted reports process every eligible media file and keep sidecar evidence."""

    sorted_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS"
    keys = [
        f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.JPG",
        f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/DJI_20260325150239_0002_D.JPG",
        f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.SRT",
        f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/DJI_20260325150240_0003_D.MP4",
    ]
    seen_embedded_keys: list[str] = []

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {"Key": key, "Size": 30, "ETag": f'"etag-{index}"'}
            for index, key in enumerate(keys)
        ]

    def fake_sidecar_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_bytes: int,
    ) -> str:
        return "[latitude: 38.5001] [longitude: -122.4001]\n"

    def fake_embedded_gps_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> list[tuple[float, float]]:
        seen_embedded_keys.append(key)
        offset = len(seen_embedded_keys) / 10000
        return [(-122.4001 - offset, 38.5001 + offset)]

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(
            parse_sidecar_content=True,
            parse_embedded_gps_content=True,
            max_embedded_gps_files_per_set=0,
            max_embedded_gps_sets=0,
            embedded_gps_sample_every=1,
            skip_embedded_gps_when_sidecar_points=False,
        ),
        object_lister=fake_lister,
        sidecar_loader=fake_sidecar_loader,
        embedded_gps_loader=fake_embedded_gps_loader,
        block_polygons=h4_block_polygons(),
    )

    extracted = report["set_validation"]["sets"][0]["extracted_metadata"]
    coordinate_summary = extracted["coordinate_summary"]
    assert seen_embedded_keys == [keys[0], keys[1], keys[3]]
    assert extracted["sidecar_gps_summary"]["point_count"] == 1
    assert extracted["embedded_gps_summary"]["media_file_count"] == 3
    assert extracted["embedded_gps_summary"]["parsed_media_file_count"] == 3
    assert extracted["embedded_gps_summary"]["point_count"] == 3
    assert coordinate_summary["source_point_counts"] == {
        "embedded_gps": 3,
        "sidecar_gps": 1,
    }
    assert coordinate_summary["source_file_counts"] == {
        "embedded_gps": 3,
        "sidecar_gps": 1,
    }
    assert coordinate_summary["files_with_gps_count"] == 4
    evidence_sources = [item["source"] for item in coordinate_summary["evidence_files"]]
    assert evidence_sources.count("embedded_gps") == 3
    assert evidence_sources.count("sidecar_gps") == 1
    video_file = coordinate_summary["evidence_files"][-1]
    assert video_file["file_name"] == "DJI_20260325150240_0003_D.MP4"
    assert video_file["point_count"] == 1


def test_build_sorted_media_metadata_report_batches_default_embedded_loader() -> None:
    """Default sorted extraction should batch selected media for one set."""

    sorted_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS"
    keys = [
        f"{sorted_prefix}/H4/2026-03-25/mini/images/DJI_20260325150238_0001_D.JPG",
        f"{sorted_prefix}/H4/2026-03-25/mini/images/DJI_20260325150239_0002_D.JPG",
    ]
    seen_batches: list[list[str]] = []

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {"Key": key, "Size": 30, "ETag": f'"etag-{index}"'}
            for index, key in enumerate(keys)
        ]

    def fake_batch_loader(
        bucket: str,
        batch_keys: Sequence[str],
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, list[tuple[float, float]]]:
        seen_batches.append(list(batch_keys))
        return {
            key: [(-122.4001 - index / 10000, 38.5001 + index / 10000)]
            for index, key in enumerate(batch_keys)
        }

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(
            parse_embedded_gps_content=True,
            max_embedded_gps_files_per_set=0,
            max_embedded_gps_sets=0,
        ),
        object_lister=fake_lister,
        embedded_gps_batch_loader=fake_batch_loader,
        block_polygons=h4_block_polygons(),
    )

    files = {item["key"]: item for item in report["files"]}
    extracted = report["set_validation"]["sets"][0]["extracted_metadata"]
    assert seen_batches == [keys]
    assert files[keys[0]]["embedded_gps_metadata"]["point_count"] == 1
    assert files[keys[1]]["embedded_gps_metadata"]["point_count"] == 1
    assert extracted["embedded_gps_summary"]["parsed_media_file_count"] == 2


def test_build_sorted_media_metadata_report_reuses_m3m_band_embedded_gps() -> None:
    """M3M multispectral sibling bands should share one embedded GPS extraction."""

    sorted_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS"
    keys = [
        f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_MS_G.TIF",
        f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_MS_R.TIF",
        f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_MS_NIR.TIF",
    ]
    seen_embedded_keys: list[str] = []

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {"Key": key, "Size": 30, "ETag": f'"etag-{index}"'}
            for index, key in enumerate(keys)
        ]

    def fake_embedded_gps_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> list[tuple[float, float]]:
        seen_embedded_keys.append(key)
        return [(-122.4001, 38.5001)]

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(
            parse_embedded_gps_content=True,
            max_embedded_gps_files_per_set=0,
            max_embedded_gps_sets=0,
        ),
        object_lister=fake_lister,
        embedded_gps_loader=fake_embedded_gps_loader,
        block_polygons=h4_block_polygons(),
    )

    files = {item["key"]: item for item in report["files"]}
    extracted = report["set_validation"]["sets"][0]["extracted_metadata"]
    assert seen_embedded_keys == [keys[0]]
    assert extracted["embedded_gps_summary"]["media_file_count"] == 3
    assert extracted["embedded_gps_summary"]["parsed_media_file_count"] == 3
    assert extracted["embedded_gps_summary"]["point_count"] == 3
    assert files[keys[0]]["embedded_gps_metadata"]["point_count"] == 1
    assert files[keys[1]]["embedded_gps_metadata"]["reused_from_key"] == keys[0]
    assert files[keys[2]]["embedded_gps_metadata"]["reuse_reason"] == (
        "reused embedded GPS extraction from same M3M capture"
    )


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
    assert len(list(cache_root.glob("*.json"))) == 1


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
