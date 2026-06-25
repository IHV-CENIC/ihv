"""Tests for unsorted-intake report building and review routing."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from map.ingestion.unsorted_intake import (
    UnsortedIntakeOptions,
    build_unsorted_media_intake_report,
    discover_unsorted_media_intake_sets,
)
from tests.map_ingestion_unsorted_report_support import (
    I360_KEY,
    M3M_JPG_KEY,
    M3M_NIR_KEY,
    M3M_SET,
    M3M_SRT_KEY,
    UNSORTED_PREFIX,
    h4_block_polygons,
    object_lister,
    s3_object,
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
        sidecar_loader=fake_sidecar_loader,
    )

    assert report["summary"] == {
        "by_asset_class": {"drone_multispectral": 1, "i360_row_video": 1},
        "by_sorting_status": {"needs_review": 2},
        "object_count": 4,
        "review_queue": {
            "by_category": {
                "block_assignment_pending": 2,
                "missing_gps": 1,
            },
            "by_priority": {"normal": 2},
            "review_item_count": 2,
        },
        "set_count": 2,
        "total_size": 100,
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
                "IHV_UPLOAD/_sorted_data/BLOCKS/_review/2026-01-07/i360/20260107_120100_022/"
            ),
            "destination_uri": (
                "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/_review/"
                "2026-01-07/i360/20260107_120100_022/"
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
        "altitude_source": "sidecar_gps",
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
        "IHV_UPLOAD/_sorted_data/BLOCKS/_review/2026-03-25/m3m/DJI_202603251450_001/"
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

    def fake_runner(command: list[str]) -> subprocess.CompletedProcess[str]:
        payloads = {
            "exiftool": [{"SourceFile": command[-1], "Make": "fixture"}],
            "ffprobe": {"streams": [{"codec_type": "video"}]},
            "gdalinfo": {"driverShortName": "GTiff"},
        }
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps(payloads[command[0]]),
            stderr="",
        )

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
        extractor_runner=fake_runner,
        rasterio_reader=lambda path: {"crs": "EPSG:4326", "name": path.name},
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


def test_unsorted_intake_filters_successfully_copied_source_objects(tmp_path: Path) -> None:
    """Accepted sets with copied source objects should disappear from unsorted reports."""

    copy_report = tmp_path / "sorting-copy-report.json"
    copy_report.write_text(
        json.dumps(
            {
                "operations": [
                    {"status": "moved", "source_key": M3M_NIR_KEY},
                    {"status": "copied", "source_key": M3M_JPG_KEY},
                    {"status": "copied", "source_key": M3M_SRT_KEY},
                ]
            }
        ),
        encoding="utf-8",
    )
    objects = [
        s3_object(M3M_NIR_KEY, size=30, etag="etag-1"),
        s3_object(M3M_JPG_KEY, size=20, etag="etag-2"),
        s3_object(M3M_SRT_KEY, size=10, etag="etag-3"),
        s3_object(I360_KEY, size=40, etag="etag-4"),
    ]

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(processed_copy_report_path=str(copy_report)),
        object_lister=object_lister(objects),
    )
    set_paths = discover_unsorted_media_intake_sets(
        UnsortedIntakeOptions(processed_copy_report_path=str(copy_report)),
        object_lister=object_lister(objects),
    )

    assert [item["relative_set_path"] for item in report["sets"]] == [
        "I360/DCIM/Camera01/20260107_120100_022"
    ]
    assert report["summary"]["object_count"] == 1
    assert set_paths == ["I360/DCIM/Camera01/20260107_120100_022"]


def test_unsorted_intake_keeps_reuploaded_source_with_new_etag(tmp_path: Path) -> None:
    """ETag-aware copy reports should not hide a new object at a reused source key."""

    copy_report = tmp_path / "sorting-copy-report.json"
    copy_report.write_text(
        json.dumps(
            {
                "operations": [
                    {
                        "status": "copied",
                        "source_key": M3M_JPG_KEY,
                        "source_etag": "old-etag",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(processed_copy_report_path=str(copy_report)),
        object_lister=object_lister([s3_object(M3M_JPG_KEY, size=20, etag="new-etag")]),
    )

    assert [item["relative_set_path"] for item in report["sets"]] == [M3M_SET]
    assert report["summary"]["object_count"] == 1


def test_unsorted_intake_assigns_block_from_sidecar_gps() -> None:
    """Parsed sidecar GPS can move a set from review into a block-specific candidate."""

    def fake_sidecar_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_bytes: int,
    ) -> str:
        """Return three points inside the fixture H4 polygon."""
        return (
            "1\n00:00:00,000 --> 00:00:00,033\n"
            "[latitude: 38.5001] [longitude: -122.4001]\n"
            "2\n00:00:00,033 --> 00:00:00,066\n"
            "[latitude: 38.5003] [longitude: -122.4003]\n"
            "3\n00:00:00,066 --> 00:00:00,099\n"
            "[latitude: 38.5005] [longitude: -122.4005]\n"
        )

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
        sidecar_loader=fake_sidecar_loader,
        block_polygons=h4_block_polygons(),
    )

    assert report["summary"]["by_sorting_status"] == {"ready": 1}
    assert report["summary"]["review_queue"]["review_item_count"] == 0
    assert report["review_queue"] == []
    media_set = report["sets"][0]
    assert media_set["sorting_candidate"]["status"] == "ready"
    assert media_set["sorting_candidate"]["block_id"] == "H4"
    assert media_set["sorting_candidate"]["destination_prefix"] == (
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
    )
    assert media_set["extracted_metadata"]["spatial_assignment"] == {
        "assignment_confidence": "high",
        "assignment_method": "gps_polygon_intersection",
        "block_counts": {"H4": 3},
        "block_id": "H4",
        "point_count": 3,
        "reasons": [],
        "suggested_block_id": "H4",
        "unmatched_point_count": 0,
    }
    assert media_set["extracted_metadata"]["capture_geometry"] == {
        "bbox": [-122.4005, 38.5001, -122.4001, 38.5005],
        "capture_path": {
            "coordinates": [
                [-122.4001, 38.5001],
                [-122.4003, 38.5003],
                [-122.4005, 38.5005],
            ],
            "type": "LineString",
        },
        "footprint": {
            "coordinates": [
                [
                    [-122.4005, 38.5001],
                    [-122.4001, 38.5001],
                    [-122.4001, 38.5005],
                    [-122.4005, 38.5005],
                    [-122.4005, 38.5001],
                ]
            ],
            "type": "Polygon",
        },
        "geometry_source": "sidecar_gps",
        "point_count": 3,
        "sources": ["sidecar_gps"],
    }
    assert media_set["extracted_metadata"]["spatial_record_candidates"] == [
        {
            "assignment_confidence": "high",
            "assignment_method": "gps_polygon_intersection",
            "block_id": "H4",
            "dataset_id": "m3m-2026-03-25-dji-202603251450-001",
            "geometry": {
                "coordinates": [
                    [-122.4001, 38.5001],
                    [-122.4003, 38.5003],
                    [-122.4005, 38.5005],
                ],
                "type": "LineString",
            },
            "geometry_source": "sidecar_gps",
            "geometry_type": "line",
            "point_count": 3,
            "spatial_asset_id": "m3m-2026-03-25-dji-202603251450-001-capture-path",
            "suggested_block_id": "H4",
        },
        {
            "assignment_confidence": "high",
            "assignment_method": "gps_polygon_intersection",
            "block_id": "H4",
            "dataset_id": "m3m-2026-03-25-dji-202603251450-001",
            "geometry": {
                "coordinates": [
                    [
                        [-122.4005, 38.5001],
                        [-122.4001, 38.5001],
                        [-122.4001, 38.5005],
                        [-122.4005, 38.5005],
                        [-122.4005, 38.5001],
                    ]
                ],
                "type": "Polygon",
            },
            "geometry_source": "derived_footprint",
            "geometry_type": "polygon",
            "point_count": 3,
            "spatial_asset_id": "m3m-2026-03-25-dji-202603251450-001-footprint",
            "suggested_block_id": "H4",
        },
    ]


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


def test_unsorted_intake_max_sets_limits_returned_sets() -> None:
    """Bounded dry runs can inspect only the first grouped upload sets."""

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(max_sets=1),
        object_lister=object_lister(
            [
                s3_object(
                    I360_KEY,
                    size=40,
                    modified="2026-02-28T02:27:55+00:00",
                ),
                s3_object(M3M_JPG_KEY, size=20, etag="etag-2"),
            ]
        ),
    )

    assert report["summary"]["object_count"] == 2
    assert report["summary"]["set_count"] == 1
    assert [item["relative_set_path"] for item in report["sets"]] == [
        "I360/DCIM/Camera01/20260107_120100_022"
    ]
    assert len(report["review_queue"]) == 1
