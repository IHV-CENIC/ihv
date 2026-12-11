"""Tests for sorted-media metadata GPS extraction behavior."""

from __future__ import annotations

from typing import Sequence

from ingestion.media.media_set_record_options import MediaInspectionReaders
from ingestion.sorting.sorted_metadata_report import build_sorted_media_metadata_report
from ingestion.sorting.sorted_metadata_report_options import MetadataReportOptions
from tests.support.block_polygon_test_support import h4_block_polygons
from tests.support.map_ingestion_unsorted_report_support import (
    recording_embedded_gps_loader,
)


def test_build_sorted_media_metadata_report_uses_embedded_gps_fallback() -> None:
    """Sorted reports use embedded GPS when sidecars provide no points."""

    video_key = "IHV/SORTED/BLOCKS/H4/2026-01-07/i360/Camera01/VID_20260107_120100_00_022.insv"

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
    ) -> dict[str, object]:
        assert key == video_key
        return {"points": [(-122.4001, 38.5001)]}

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(
            parse_sidecar_content=True,
            parse_embedded_gps_content=True,
            max_embedded_gps_files_per_set=1,
            max_embedded_gps_sets=1,
            max_embedded_gps_media_bytes=100,
        ),
        object_lister=fake_lister,
        readers=MediaInspectionReaders(embedded_gps_loader=fake_embedded_gps_loader),
        block_polygons=h4_block_polygons(),
    )

    sorted_set = report["set_validation"]["sets"][0]
    extracted = sorted_set["extracted_metadata"]
    assert sorted_set["status"] == "ready"
    assert extracted["embedded_gps_summary"]["point_count"] == 1
    assert extracted["spatial_assignment"]["block_id"] == "H4"
    assert extracted["capture_geometry"]["geometry_source"] == "embedded_gps"


def test_sorted_review_groups_daily_i360_videos_with_majority_block_hits() -> None:
    """Sorted review retains one source/day/block I360 set with its block evidence."""

    prefix = "IHV/SORTED/BLOCKS/H4/2026-01-07/i360"
    first_key = f"{prefix}/20260107_120100_022/VID_20260107_120100_00_022.insv"
    second_key = f"{prefix}/20260107_120200_023/VID_20260107_120200_00_023.insv"
    polygons = {
        "H4": [[(-122.41, 38.49), (-122.40, 38.49), (-122.40, 38.51), (-122.41, 38.51)]],
        "H5": [[(-122.40, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.40, 38.51)]],
    }

    def fake_lister(
        bucket: str,
        list_prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {"Key": first_key, "Size": 30, "ETag": '"etag-first"'},
            {"Key": second_key, "Size": 30, "ETag": '"etag-second"'},
        ]

    def fake_embedded_gps_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, object]:
        assert key in {first_key, second_key}
        if key == first_key:
            return {"points": []}
        return {
            "points": [
                (-122.4050, 38.5000),
                (-122.4051, 38.5001),
                (-122.3950, 38.5000),
            ]
        }

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(
            parse_embedded_gps_content=True,
            max_embedded_gps_files_per_set=1,
            max_embedded_gps_sets=0,
            max_embedded_gps_media_bytes=100,
        ),
        object_lister=fake_lister,
        readers=MediaInspectionReaders(embedded_gps_loader=fake_embedded_gps_loader),
        block_polygons=polygons,
    )

    sorted_sets = report["set_validation"]["sets"]
    assert len(sorted_sets) == 1
    sorted_set = sorted_sets[0]
    assert sorted_set["relative_set_path"] == "H4/2026-01-07/i360/i360-2026-01-07-h4"
    assert sorted_set["status"] == "ready"
    spatial = sorted_set["extracted_metadata"]["spatial_assignment"]
    assert spatial["block_id"] == "H4"
    assert spatial["assignment_method"] == "single_block_source_day_group"
    assert spatial["point_count"] == 3
    assert sorted_set["set_flags"] == []
    assert sorted_set["set_quality"]["gps_point_count"] == 3
    action_group = sorted_set["extracted_metadata"]["i360_action_group"]
    assert action_group["grouped_for"] == "sorted_validation_and_actions"
    assert action_group["member_relative_set_paths"] == [
        "H4/2026-01-07/i360/20260107_120100_022",
        "H4/2026-01-07/i360/20260107_120200_023",
    ]


def test_build_sorted_media_metadata_report_skips_embedded_gps_with_sidecars() -> None:
    """Sidecar GPS should avoid redundant embedded media downloads by default."""

    sorted_prefix = "IHV/SORTED/BLOCKS"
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
    ) -> dict[str, object]:
        raise AssertionError("embedded GPS loader should not run when sidecar GPS exists")

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(
            parse_sidecar_content=True,
            parse_embedded_gps_content=True,
        ),
        object_lister=fake_lister,
        readers=MediaInspectionReaders(
            sidecar_loader=fake_sidecar_loader, embedded_gps_loader=unexpected_embedded_loader
        ),
        block_polygons=h4_block_polygons(),
    )

    files = {item["key"]: item for item in report["files"]}
    extracted = report["set_validation"]["sets"][0]["extracted_metadata"]
    assert files[image_key]["embedded_gps_metadata"] == {
        "parsed": False,
        "point_count": 0,
        "first_point": None,
        "last_point": None,
        "reason": "skipped embedded GPS extraction because sidecar GPS points were parsed",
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


def test_sorted_metadata_skips_unparseable_gps_sidecar_downloads() -> None:
    """Large GPS sidecar record types should not be downloaded when no parser uses them."""

    sidecar_key = "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_001/DJI_202601081523_001_PPKOBS.obs"

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [{"Key": sidecar_key, "Size": 5_000_000, "ETag": '"etag-obs"'}]

    def unexpected_sidecar_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_bytes: int,
    ) -> str:
        raise AssertionError("unparseable OBS sidecars should not be downloaded")

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(parse_sidecar_content=True),
        object_lister=fake_lister,
        readers=MediaInspectionReaders(sidecar_loader=unexpected_sidecar_loader),
    )

    assert report["files"][0]["sidecar_gps_metadata"] == {
        "parsed": False,
        "reason": "unsupported GPS sidecar text extension",
        "point_count": 0,
    }


def test_build_sorted_media_metadata_report_processes_all_embedded_media() -> None:
    """Sorted reports process every eligible media file and keep sidecar evidence."""

    sorted_prefix = "IHV/SORTED/BLOCKS"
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
    ) -> dict[str, object]:
        seen_embedded_keys.append(key)
        offset = len(seen_embedded_keys) / 10000
        return {"points": [(-122.4001 - offset, 38.5001 + offset)]}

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
        readers=MediaInspectionReaders(
            sidecar_loader=fake_sidecar_loader, embedded_gps_loader=fake_embedded_gps_loader
        ),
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

    sorted_prefix = "IHV/SORTED/BLOCKS"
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
    ) -> dict[str, dict[str, object]]:
        seen_batches.append(list(batch_keys))
        return {
            key: {"points": [(-122.4001 - index / 10000, 38.5001 + index / 10000)]}
            for index, key in enumerate(batch_keys)
        }

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(
            parse_embedded_gps_content=True,
            max_embedded_gps_files_per_set=0,
            max_embedded_gps_sets=0,
        ),
        object_lister=fake_lister,
        readers=MediaInspectionReaders(embedded_gps_batch_loader=fake_batch_loader),
        block_polygons=h4_block_polygons(),
    )

    files = {item["key"]: item for item in report["files"]}
    extracted = report["set_validation"]["sets"][0]["extracted_metadata"]
    assert seen_batches == [keys]
    assert files[keys[0]]["embedded_gps_metadata"]["point_count"] == 1
    assert files[keys[1]]["embedded_gps_metadata"]["point_count"] == 1
    assert extracted["embedded_gps_summary"]["parsed_media_file_count"] == 2


def test_build_sorted_media_metadata_report_uses_current_m3m_band_extraction() -> None:
    """Current intake logic extracts each M3M band through its batch-capable path."""

    sorted_prefix = "IHV/SORTED/BLOCKS"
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

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(
            parse_embedded_gps_content=True,
            max_embedded_gps_files_per_set=0,
            max_embedded_gps_sets=0,
        ),
        object_lister=fake_lister,
        readers=MediaInspectionReaders(
            embedded_gps_loader=recording_embedded_gps_loader(seen_embedded_keys)
        ),
        block_polygons=h4_block_polygons(),
    )

    files = {item["key"]: item for item in report["files"]}
    extracted = report["set_validation"]["sets"][0]["extracted_metadata"]
    assert seen_embedded_keys == sorted(keys)
    assert extracted["embedded_gps_summary"]["media_file_count"] == 3
    assert extracted["embedded_gps_summary"]["parsed_media_file_count"] == 3
    assert extracted["embedded_gps_summary"]["point_count"] == 3
    assert files[keys[0]]["embedded_gps_metadata"]["point_count"] == 1
    assert all("reused_from_key" not in files[key]["embedded_gps_metadata"] for key in keys)
