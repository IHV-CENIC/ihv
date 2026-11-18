"""Tests for unsorted-intake report building and review routing."""

from __future__ import annotations

from pathlib import Path

from ingestion.media.media_set_record_options import MediaInspectionReaders
from ingestion.intake.unsorted_intake import build_unsorted_media_intake_report
from ingestion.intake.unsorted_intake_options import UnsortedIntakeOptions
from tests.support.block_polygon_test_support import h4_block_polygons
from tests.support.map_ingestion_unsorted_report_support import (
    H4_FOOTPRINT_GPS_POINTS,
    I360_KEY,
    M3M_JPG_KEY,
    M3M_NIR_KEY,
    M3M_SET,
    M3M_SRT_KEY,
    UNSORTED_PREFIX,
    object_lister,
    s3_object,
    srt_gps_sidecar_loader,
    successful_extractor_runner,
)


def test_build_unsorted_media_intake_report_creates_sorting_candidates() -> None:
    """Unsorted intake groups uploads and proposes canonical sorted destinations."""

    def fake_sidecar_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_bytes: int,
    ) -> str:
        """Return one GPS-bearing sidecar payload for the unsorted intake report path."""
        assert bucket == "ihv-cenic"
        assert key.endswith(".SRT")
        assert endpoint_url == "https://s3-west.nrp-nautilus.io"
        assert max_bytes == 64_000
        return (
            "1\n00:00:00,000 --> 00:00:00,033\n"
            "[latitude: 38.5001] [longitude: -122.4001] [rel_alt: 32.5]\n"
        )

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(
            endpoint_url="https://s3-west.nrp-nautilus.io",
            parse_sidecar_content=True,
        ),
        object_lister=object_lister(
            [
                s3_object(
                    M3M_NIR_KEY,
                    size=30,
                    modified="2026-03-26T02:04:46+00:00",
                    etag="etag-1",
                ),
                s3_object(M3M_JPG_KEY, size=20, etag="etag-2"),
                s3_object(
                    M3M_SRT_KEY,
                    size=10,
                    modified="2026-03-26T02:01:12+00:00",
                    etag="etag-3",
                ),
                s3_object(
                    I360_KEY,
                    size=40,
                    modified="2026-02-28T02:27:55+00:00",
                    etag="etag-4",
                ),
            ]
        ),
        readers=MediaInspectionReaders(sidecar_loader=fake_sidecar_loader),
    )

    assert report["summary"] == {
        "by_asset_class": {"drone_multispectral": 1, "i360_row_video": 1},
        "by_sorting_status": {"needs_review": 2},
        "object_count": 4,
        "review_queue": {
            "by_category": {
                "block_assignment_pending": 2,
                "missing_gps": 1,
                "tiny_capture": 1,
            },
            "by_priority": {"normal": 2},
            "review_item_count": 2,
        },
        "set_count": 2,
        "total_size": 100,
        "by_set_flag": {"no_gps": 1, "tiny": 1},
    }
    assert report["review_queue"][0] == {
        "asset_class": "i360_row_video",
        "categories": ["block_assignment_pending", "missing_gps"],
        "evidence": {
            "capture_date": "2026-01-07",
            "capture_date_source": "filename",
            "extensions": [".insv"],
            "required_tools": ["exiftool", "ffprobe"],
            "sample_keys": [I360_KEY],
            "set_flags": ["no_gps"],
            "sidecar_gps_summary": {
                "first_point": None,
                "last_point": None,
                "parsed_sidecar_file_count": 0,
                "point_count": 0,
                "sidecar_file_count": 0,
            },
        },
        "modality": "i360",
        "priority": "normal",
        "reasons": [
            "block assignment requires GPS/GIS classification",
            "no GPS sidecar or embedded media points were parsed",
        ],
        "relative_set_path": "I360/DCIM/Camera01/20260107_120100_022",
        "review_id": "i360-2026-01-07-20260107-120100-022",
        "scope": "unsorted_media_set",
        "set_id": "i360-2026-01-07-20260107-120100-022",
        "sorting_candidate": {
            "block_id": None,
            "capture_date": "2026-01-07",
            "destination_prefix": (
                "IHV/SORTED/BLOCKS/_review/2026-01-07/i360/20260107_120100_022/"
            ),
            "destination_uri": (
                "s3://ihv-cenic/IHV/SORTED/BLOCKS/_review/2026-01-07/i360/20260107_120100_022/"
            ),
            "status": "needs_review",
        },
        "source": "i360",
        "status": "open",
        "suggested_actions": [
            "run spatial classification or manually assign the vineyard block",
            "extract embedded GPS or attach a sidecar before automated copy/tagging",
        ],
    }
    m3m_set = report["sets"][1]
    assert m3m_set["relative_set_path"] == "M3M/DJI_202603251450_001"
    assert m3m_set["classification"]["asset_class"] == "drone_multispectral"
    assert m3m_set["extracted_metadata"]["capture_date"] == "2026-03-25"
    assert m3m_set["extracted_metadata"]["capture_date_source"] == "filename"
    assert m3m_set["extracted_metadata"]["multispectral_bands"] == ["NIR"]
    assert m3m_set["extracted_metadata"]["required_extractor_packages"] == [
        "exiftool",
        "gdal",
        "rasterio",
    ]
    assert m3m_set["extracted_metadata"]["required_tools"] == [
        "exiftool",
        "gdalinfo",
        "rasterio",
        "sidecar_parser",
    ]
    assert m3m_set["extracted_metadata"]["sidecar_gps_summary"] == {
        "altitude_count": 1,
        "altitude_reference": "relative",
        "altitude_reference_counts": {"relative": 1},
        "altitude_tag_counts": {"rel_alt": 1},
        "average_altitude_m": 32.5,
        "first_point": [-122.4001, 38.5001],
        "first_altitude_m": 32.5,
        "last_point": [-122.4001, 38.5001],
        "last_altitude_m": 32.5,
        "max_altitude_m": 32.5,
        "min_altitude_m": 32.5,
        "parsed_sidecar_file_count": 1,
        "point_count": 1,
        "sidecar_file_count": 1,
    }
    assert m3m_set["extracted_metadata"]["altitude_summary"] == {
        "altitude_count": 1,
        "altitude_reference": "relative",
        "altitude_reference_counts": {"relative": 1},
        "altitude_source": "sidecar_gps",
        "altitude_tag_counts": {"rel_alt": 1},
        "average_altitude_m": 32.5,
        "first_altitude_m": 32.5,
        "last_altitude_m": 32.5,
        "max_altitude_m": 32.5,
        "min_altitude_m": 32.5,
    }
    tif_file = next(item for item in m3m_set["files"] if item["extension"] == ".tif")
    jpg_file = next(item for item in m3m_set["files"] if item["extension"] == ".jpg")
    srt_file = next(item for item in m3m_set["files"] if item["extension"] == ".srt")
    assert [item["tool"] for item in tif_file["extraction_requirements"]] == [
        "exiftool",
        "gdalinfo",
        "rasterio",
    ]
    assert [item["tool"] for item in jpg_file["extraction_requirements"]] == ["exiftool"]
    assert srt_file["sidecar_gps_metadata"]["point_count"] == 1
    assert m3m_set["sorting_candidate"]["destination_prefix"] == (
        "IHV/SORTED/BLOCKS/_review/2026-03-25/m3m/DJI_202603251450_001/"
    )
    assert (
        "block assignment requires GPS/GIS classification"
        in m3m_set["sorting_candidate"]["reasons"]
    )


def test_unsorted_intake_records_extractor_outputs(tmp_path: Path) -> None:
    """Opt-in unsorted intake records extractor outputs for review evidence."""

    for key in (M3M_NIR_KEY, I360_KEY):
        local_path = tmp_path / key
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_text("fixture", encoding="utf-8")

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(
            record_extractor_outputs=True,
            extractor_local_root=str(tmp_path),
        ),
        object_lister=object_lister(
            [
                s3_object(M3M_NIR_KEY, size=30, etag="etag-tif"),
                s3_object(I360_KEY, size=40, etag="etag-video"),
            ]
        ),
        readers=MediaInspectionReaders(
            extractor_runner=successful_extractor_runner,
            rasterio_reader=lambda path: {"crs": "EPSG:4326", "name": path.name},
        ),
    )

    files = {item["key"]: item for media_set in report["sets"] for item in media_set["files"]}
    assert [item["tool"] for item in files[M3M_NIR_KEY]["extractor_outputs"]] == [
        "exiftool",
        "gdalinfo",
        "rasterio",
    ]
    assert [item["tool"] for item in files[I360_KEY]["extractor_outputs"]] == [
        "exiftool",
        "ffprobe",
    ]
    summaries = {
        item["relative_set_path"]: item["extracted_metadata"]["extractor_outputs_summary"]
        for item in report["sets"]
    }
    assert summaries[M3M_SET] == {
        "by_status": {"succeeded": 3},
        "by_tool": {
            "exiftool": {"succeeded": 1},
            "gdalinfo": {"succeeded": 1},
            "rasterio": {"succeeded": 1},
        },
        "output_count": 3,
    }
    assert summaries["I360/DCIM/Camera01/20260107_120100_022"] == {
        "by_status": {"succeeded": 2},
        "by_tool": {
            "exiftool": {"succeeded": 1},
            "ffprobe": {"succeeded": 1},
        },
        "output_count": 2,
    }


def test_unsorted_intake_assigns_block_from_sidecar_gps() -> None:
    """Parsed sidecar GPS can move a set from review into a block-specific candidate."""

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(parse_sidecar_content=True),
        object_lister=object_lister(
            [
                s3_object(
                    M3M_NIR_KEY,
                    size=30,
                    modified="2026-03-26T02:04:46+00:00",
                ),
                s3_object(
                    M3M_SRT_KEY,
                    size=10,
                    modified="2026-03-26T02:01:12+00:00",
                    etag="etag-2",
                ),
            ]
        ),
        readers=MediaInspectionReaders(
            sidecar_loader=srt_gps_sidecar_loader(H4_FOOTPRINT_GPS_POINTS)
        ),
        block_polygons=h4_block_polygons(),
    )

    assert report["summary"]["by_sorting_status"] == {"ready": 1}
    assert report["summary"]["review_queue"]["review_item_count"] == 0
    assert report["review_queue"] == []
    media_set = report["sets"][0]
    assert media_set["sorting_candidate"]["status"] == "ready"
    assert media_set["sorting_candidate"]["block_id"] == "H4"
    assert media_set["sorting_candidate"]["destination_prefix"] == (
        "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
    )
    assignment = media_set["extracted_metadata"]["spatial_assignment"]
    assert assignment["assignment_confidence"] == "medium"
    assert assignment["assignment_method"] == "gps_footprint_contains_field_block"
    assert assignment["block_id"] == "H4"
    assert assignment["point_count"] == 4
    assert assignment["boundary_fit"]["contained_field_blocks"] == ["H4"]
    geometry = media_set["extracted_metadata"]["capture_geometry"]
    assert geometry["bbox"] == [-122.412, 38.488, -122.388, 38.512]
    assert geometry["point_count"] == 4
    assert geometry["footprint"]["type"] == "Polygon"
    records = media_set["extracted_metadata"]["spatial_record_candidates"]
    assert [item["geometry_type"] for item in records] == ["line", "polygon"]
    assert {item["assignment_method"] for item in records} == {
        "gps_footprint_contains_field_block"
    }


def test_unsorted_intake_keeps_a7cr_pair_and_uses_embedded_camera_metadata() -> None:
    """A7CR ARW/HIF pairs should sort together with camera capture evidence."""

    arw_key = f"{UNSORTED_PREFIX}/a7cr/DSC00147.ARW"
    hif_key = f"{UNSORTED_PREFIX}/a7cr/DSC00147.HIF"

    def fake_embedded_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, object]:
        assert bucket == "ihv-cenic"
        assert key in {arw_key, hif_key}
        return {
            "camera_make": "SONY",
            "camera_model": "ILCE-7CR",
            "capture_datetime": "2026-08-06T16:12:57",
            "capture_datetime_source": "DateTimeOriginal",
            "points": [(-122.4001, 38.5001)],
        }

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(parse_embedded_gps_content=True),
        object_lister=object_lister(
            [
                s3_object(arw_key, size=75_628_544, etag="etag-arw"),
                s3_object(hif_key, size=16_691_200, etag="etag-hif"),
            ]
        ),
        readers=MediaInspectionReaders(embedded_gps_loader=fake_embedded_loader),
        block_polygons=h4_block_polygons(),
    )

    assert report["summary"]["set_count"] == 1
    media_set = report["sets"][0]
    assert media_set["relative_set_path"] == "a7cr/DSC00147"
    assert [item["extension"] for item in media_set["files"]] == [".arw", ".hif"]
    assert media_set["classification"] == {
        "asset_class": "drone_rgb_image",
        "confidence": "medium",
        "modality": "rgb",
        "reasons": [],
    }
    extracted = media_set["extracted_metadata"]
    assert extracted["source"] == "a7cr"
    assert extracted["capture_date"] == "2026-08-06"
    assert extracted["capture_date_source"] == "embedded_metadata"
    assert extracted["embedded_gps_summary"]["camera_makes"] == ["SONY"]
    assert extracted["embedded_gps_summary"]["camera_models"] == ["ILCE-7CR"]
    assert extracted["embedded_gps_summary"]["point_count"] == 2
    assert media_set["sorting_candidate"]["destination_prefix"] == (
        "IHV/SORTED/BLOCKS/H4/2026-08-06/a7cr/DSC00147/"
    )


def test_unsorted_review_queue_classifies_unknown_source_and_missing_timestamp() -> None:
    """Review queue records expose actionable categories for edge cases."""

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(),
        object_lister=object_lister(
            [s3_object(f"{UNSORTED_PREFIX}/mystery/README.txt", size=10, modified=None)]
        ),
    )

    assert report["summary"]["review_queue"] == {
        "by_category": {
            "block_assignment_pending": 1,
            "missing_gps": 1,
            "missing_timestamp": 1,
            "unknown_source_type": 1,
        },
        "by_priority": {"high": 1},
        "review_item_count": 1,
    }
    review_item = report["review_queue"][0]
    assert review_item["categories"] == [
        "block_assignment_pending",
        "missing_gps",
        "missing_timestamp",
        "unknown_source_type",
    ]
    assert "source type is unknown" in review_item["reasons"]
    assert review_item["priority"] == "high"


def test_june_8_mini_zero_gps_is_reviewed_without_a_block_candidate() -> None:
    """A Mini SRT with only missing-GPS markers must enter the GPS review queue."""

    set_prefix = f"{UNSORTED_PREFIX}/Mini/2026-06-08/DJI_20260608122112_0004"
    stem = "DJI_20260608122112_0004_D_point2"
    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(parse_sidecar_content=True),
        object_lister=object_lister(
            [
                s3_object(f"{set_prefix}/{stem}.MP4", size=10),
                s3_object(f"{set_prefix}/{stem}.SRT", size=10),
            ]
        ),
        readers=MediaInspectionReaders(
            sidecar_loader=srt_gps_sidecar_loader(
                ((0.0, 0.0),) * 630,
                expected_key=f"{set_prefix}/{stem}.SRT",
            )
        ),
    )

    assert report["summary"]["set_count"] == 1
    media_set = report["sets"][0]
    assert media_set["extracted_metadata"]["sidecar_gps_summary"]["point_count"] == 0
    assert media_set["sorting_candidate"]["status"] == "needs_review"
    assert media_set["sorting_candidate"]["block_id"] is None
    assert "missing_gps" in report["review_queue"][0]["categories"]
