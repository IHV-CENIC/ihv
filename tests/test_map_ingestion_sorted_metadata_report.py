"""Tests for sorted-media metadata-report builders and CLI output."""

from __future__ import annotations

import csv
import json
import subprocess
from pathlib import Path
from typing import Sequence

import pytest
from map.ingestion.cli import main as ingestion_main
from map.ingestion.dagster_previews import sorted_media_metadata_preview
from map.ingestion.metadata_report import (
    MetadataReportOptions,
    build_sorted_media_metadata_report,
    build_sorted_media_metadata_report_for_set,
    discover_sorted_media_metadata_sets,
    merge_sorted_media_metadata_reports,
)
from map.ingestion.s3_scanner import SortedMediaObject
from map.ingestion.s3_text_objects import load_s3_text_object
from map.ingestion.sorted_embedded_gps import sorted_embedded_gps_cache_path
from map.ingestion.sorted_set_report_cache import sorted_set_report_cache_path
from map.ingestion.sorted_media_tag_mismatches import (
    build_sorted_media_tag_mismatch_report,
    write_sorted_media_tag_mismatch_reports,
)
from tests.map_ingestion_unsorted_report_support import h4_block_polygons


def _split_block_polygons() -> dict[str, list[list[tuple[float, float]]]]:
    return {
        "H4": [
            [
                (-122.41, 38.49),
                (-122.39, 38.49),
                (-122.39, 38.51),
                (-122.41, 38.51),
            ]
        ],
        "H5": [
            [
                (-122.45, 38.49),
                (-122.43, 38.49),
                (-122.43, 38.51),
                (-122.45, 38.51),
            ]
        ],
    }


def test_load_s3_text_object_uses_configured_aws_cli(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Allow sidecar text loading to use the same AWS CLI path as inventory scans."""

    commands: list[list[str]] = []
    monkeypatch.setenv("MAP_AWS_CLI", "/dagster-home/venv/bin/aws")

    class FakeProc:
        returncode = 0
        stdout = b"sidecar text"

    def fake_run(command: list[str], **kwargs: object) -> FakeProc:
        commands.append(command)
        assert kwargs["check"] is False
        assert kwargs["capture_output"] is True
        return FakeProc()

    monkeypatch.setattr("map.ingestion.s3_text_objects.subprocess.run", fake_run)

    assert (
        load_s3_text_object(
            "ihv-cenic",
            "IHV_UPLOAD/_unsorted/set/file.MRK",
            "https://s3-west.nrp-nautilus.io",
            64_000,
        )
        == "sidecar text"
    )
    assert commands == [
        [
            "/dagster-home/venv/bin/aws",
            "--endpoint-url",
            "https://s3-west.nrp-nautilus.io",
            "s3",
            "cp",
            "s3://ihv-cenic/IHV_UPLOAD/_unsorted/set/file.MRK",
            "-",
        ]
    ]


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


def test_build_sorted_media_metadata_report_links_sidecars() -> None:
    """Fresh reports include every file plus media/sidecar links and filename metadata."""

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        """Return one sorted media set containing media, sidecar, and multispectral files."""
        return [
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/"
                    "DJI_20251003120455_0383_D.JPG"
                ),
                "Size": 20,
                "LastModified": "2026-02-27T20:09:52+00:00",
                "ETag": '"etag-1"',
            },
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/"
                    "DJI_20251003120455_0383_D.SRT"
                ),
                "Size": 10,
                "LastModified": "2026-02-27T20:09:53+00:00",
                "ETag": '"etag-2"',
            },
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/"
                    "DJI_20251003120455_0383_MS_NIR.TIF"
                ),
                "Size": 30,
                "LastModified": "2026-02-27T20:09:54+00:00",
                "ETag": '"etag-3"',
            },
        ]

    def fake_sidecar_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_bytes: int,
    ) -> str:
        """Return deterministic SRT content for metadata-report sidecar parsing."""
        assert key.endswith(".SRT")
        return "1\n00:00:00,000 --> 00:00:01,000\nGPS: 38.1,-122.1\n"

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(endpoint_url="https://s3-west.nrp-nautilus.io"),
        object_lister=fake_lister,
        sidecar_loader=fake_sidecar_loader,
    )

    files = {item["file_name"]: item for item in report["files"]}
    assert report["summary"]["file_count"] == 3
    assert report["summary"]["by_role"] == {"media": 2, "sidecar": 1}
    assert report["summary"]["set_validation"] == {
        "by_finding_category": {},
        "by_priority": {},
        "ready_set_count": 1,
        "review_needed_set_count": 0,
        "set_count": 1,
    }
    assert report["set_validation"]["sets"][0]["status"] == "ready"
    assert report["set_validation"]["sets"][0]["asset_class"] == "drone_multispectral"
    assert files["DJI_20251003120455_0383_D.JPG"]["sidecar_keys"] == [
        "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/"
        "DJI_001/DJI_20251003120455_0383_D.SRT"
    ]
    assert files["DJI_20251003120455_0383_D.JPG"]["filename_metadata"] == {
        "camera_suffix": "D",
        "date_token": "20251003",
        "time_token": "120455",
    }
    assert (
        files["DJI_20251003120455_0383_MS_NIR.TIF"]["filename_metadata"]["multispectral_band"]
        == "NIR"
    )
    assert files["DJI_20251003120455_0383_D.SRT"]["paired_media_keys"] == [
        "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/"
        "DJI_001/DJI_20251003120455_0383_D.JPG"
    ]
    assert files["DJI_20251003120455_0383_D.SRT"]["sidecar_content_metadata"] == {
        "byte_count": 49,
        "first_timing": "00:00:00,000 --> 00:00:01,000",
        "last_timing": "00:00:00,000 --> 00:00:01,000",
        "line_count": 3,
        "parsed": True,
        "srt_timing_count": 1,
    }


def test_build_sorted_media_metadata_report_flags_spatial_block_discrepancy() -> None:
    """Sorted reports compare GPS-derived block assignment with the folder block."""

    sorted_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS"
    media_key = (
        f"{sorted_prefix}/H5/2026-03-25/m3m/DJI_001/"
        "DJI_20260325150238_0001_D.JPG"
    )
    sidecar_key = (
        f"{sorted_prefix}/H5/2026-03-25/m3m/DJI_001/"
        "DJI_20260325150238_0001_D.SRT"
    )

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {"Key": media_key, "Size": 30, "ETag": '"etag-media"'},
            {"Key": sidecar_key, "Size": 10, "ETag": '"etag-sidecar"'},
        ]

    def fake_sidecar_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_bytes: int,
    ) -> str:
        assert key == sidecar_key
        return (
            "1\n00:00:00,000 --> 00:00:00,033\n"
            "[latitude: 38.5001] [longitude: -122.4001]\n"
            "2\n00:00:00,033 --> 00:00:00,066\n"
            "[latitude: 38.5003] [longitude: -122.4003]\n"
        )

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(parse_sidecar_content=True),
        object_lister=fake_lister,
        sidecar_loader=fake_sidecar_loader,
        block_polygons=h4_block_polygons(),
    )

    validation = report["set_validation"]
    sorted_set = validation["sets"][0]
    extracted = sorted_set["extracted_metadata"]
    assert validation["by_finding_category"] == {"spatial_discrepancy": 1}
    assert validation["review_needed_set_count"] == 1
    assert sorted_set["status"] == "needs_review"
    assert sorted_set["path_metadata"]["block_id"] == "H5"
    assert extracted["spatial_assignment"]["block_id"] == "H4"
    assert extracted["sidecar_gps_summary"]["point_count"] == 2
    assert extracted["capture_geometry"]["geometry_source"] == "sidecar_gps"
    assert sorted_set["findings"] == [
        {
            "category": "spatial_discrepancy",
            "message": "sorted path block H5 does not match GPS-assigned block H4",
            "priority": "high",
        }
    ]


def test_build_sorted_media_metadata_report_flags_split_candidate() -> None:
    """Contiguous multi-block GPS sections should be a split finding, not a move."""

    sorted_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS"
    media_key = (
        f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/"
        "DJI_20260325150238_0001_D.JPG"
    )
    sidecar_key = (
        f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/"
        "DJI_20260325150238_0001_D.SRT"
    )

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {"Key": media_key, "Size": 30, "ETag": '"etag-media"'},
            {"Key": sidecar_key, "Size": 10, "ETag": '"etag-sidecar"'},
        ]

    def fake_sidecar_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_bytes: int,
    ) -> str:
        assert key == sidecar_key
        return (
            "1\n00:00:00,000 --> 00:00:00,033\n"
            "[latitude: 38.5001] [longitude: -122.4001]\n"
            "2\n00:00:00,033 --> 00:00:00,066\n"
            "[latitude: 38.5002] [longitude: -122.4002]\n"
            "3\n00:00:00,066 --> 00:00:00,099\n"
            "[latitude: 38.5001] [longitude: -122.4401]\n"
            "4\n00:00:00,099 --> 00:00:00,132\n"
            "[latitude: 38.5002] [longitude: -122.4402]\n"
        )

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(parse_sidecar_content=True),
        object_lister=fake_lister,
        sidecar_loader=fake_sidecar_loader,
        block_polygons=_split_block_polygons(),
    )

    validation = report["set_validation"]
    sorted_set = validation["sets"][0]
    extracted = sorted_set["extracted_metadata"]
    split_candidate = extracted["split_candidate"]
    assert validation["by_finding_category"] == {"split_candidate": 1}
    assert sorted_set["status"] == "needs_review"
    assert extracted["spatial_assignment"]["assignment_method"] == "tied_gps_block_counts"
    assert split_candidate["blocks"] == ["H4", "H5"]
    assert split_candidate["section_count"] == 2
    assert [section["block_id"] for section in split_candidate["sections"]] == ["H4", "H5"]
    assert sorted_set["findings"][0]["category"] == "split_candidate"


def test_sorted_media_tag_mismatch_reports_flatten_findings(tmp_path: Path) -> None:
    """Sorted mismatch artifacts should mirror needs-review set findings."""

    metadata_report = {
        "source": {
            "uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/",
        },
        "summary": {
            "set_validation": {
                "ready_set_count": 1,
                "review_needed_set_count": 1,
            }
        },
        "set_validation": {
            "sets": [
                {
                    "relative_set_path": "H5/2026-03-25/m3m/DJI_001",
                    "asset_class": "drone_multispectral",
                    "modality": "multispectral",
                    "classification_confidence": "high",
                    "path_metadata": {
                        "block_id": "H5",
                        "capture_date": "2026-03-25",
                        "source": "m3m",
                        "set_name": "DJI_001",
                    },
                    "extracted_metadata": {
                        "classification": {
                            "asset_class": "drone_multispectral",
                            "modality": "multispectral",
                        },
                        "spatial_assignment": {
                            "block_id": "H4",
                            "block_counts": {"H4": 7, "H5": 3},
                            "point_count": 10,
                            "suggested_block_id": "H4",
                            "assignment_confidence": "high",
                            "unmatched_point_count": 0,
                        },
                    },
                    "findings": [
                        {
                            "category": "spatial_discrepancy",
                            "priority": "high",
                            "message": (
                                "sorted path block H5 does not match "
                                "GPS-assigned block H4"
                            ),
                        }
                    ],
                }
            ]
        },
    }

    report = build_sorted_media_tag_mismatch_report(metadata_report)
    paths = write_sorted_media_tag_mismatch_reports(
        metadata_report,
        tmp_path / "sorted-media-tag-mismatches",
    )

    assert report["flagged_count"] == 1
    assert report["ready_set_count"] == 1
    assert report["review_needed_set_count"] == 1
    assert report["rows"][0] == {
        "relative_set_path": "H5/2026-03-25/m3m/DJI_001",
        "path_block": "H5",
        "capture_date": "2026-03-25",
        "source": "m3m",
        "set_name": "DJI_001",
        "asset_class": "drone_multispectral",
        "modality": "multispectral",
        "classification_confidence": "high",
        "metadata_asset_class": "drone_multispectral",
        "metadata_modality": "multispectral",
        "gps_block": "H4",
        "gps_suggested_block": "H4",
        "gps_assignment_confidence": "high",
        "gps_point_count": 10,
        "gps_unmatched_point_count": 0,
        "gps_unmatched_percent": 0.0,
        "path_block_point_count": 3,
        "path_block_percent": 30.0,
        "gps_block_point_count": 7,
        "gps_block_percent": 70.0,
        "gps_suggested_block_point_count": 7,
        "gps_suggested_block_percent": 70.0,
        "gps_block_percentages": "H4: 7/10 (70.0%); H5: 3/10 (30.0%)",
        "split_candidate_blocks": "",
        "split_candidate_section_count": "",
        "split_candidate_overlap_percent": "",
        "split_candidate_sections": "",
        "split_candidate_plan_status": "",
        "split_candidate_plan_json": "",
        "review_action": "move_block",
        "finding_category": "spatial_discrepancy",
        "priority": "high",
        "message": "sorted path block H5 does not match GPS-assigned block H4",
    }
    assert json.loads(paths["json"].read_text(encoding="utf-8")) == report
    with paths["csv"].open(encoding="utf-8", newline="") as handle:
        csv_rows = list(csv.DictReader(handle))
    assert csv_rows[0]["gps_point_count"] == "10"
    assert csv_rows[0]["path_block_percent"] == "30.0"
    assert csv_rows[0]["gps_suggested_block_percent"] == "70.0"
    markdown = paths["md"].read_text(encoding="utf-8")
    assert "Flagged sets: 1" in markdown
    assert "H5/2026-03-25/m3m/DJI_001" in markdown
    assert "30.0%" in markdown
    assert "H4: 7/10 (70.0%)" in markdown


def test_sorted_media_tag_mismatch_reports_include_split_candidate_details() -> None:
    """Flattened mismatch rows should expose split-candidate report details."""

    metadata_report = {
        "summary": {"set_validation": {"review_needed_set_count": 1}},
        "files": [
            {
                "relative_parent": "H4/2026-03-25/m3m/DJI_001",
                "relative_path": (
                    "H4/2026-03-25/m3m/DJI_001/"
                    "DJI_20260325150238_0001_D.JPG"
                ),
                "role": "media",
                "filename_metadata": {"point_index": 1},
            },
            {
                "relative_parent": "H4/2026-03-25/m3m/DJI_001",
                "relative_path": (
                    "H4/2026-03-25/m3m/DJI_001/"
                    "DJI_20260325150239_0002_D.JPG"
                ),
                "role": "media",
                "filename_metadata": {"point_index": 2},
            },
            {
                "relative_parent": "H4/2026-03-25/m3m/DJI_001",
                "relative_path": "H4/2026-03-25/m3m/DJI_001/DJI_001.MRK",
                "role": "sidecar",
            },
        ],
        "set_validation": {
            "sets": [
                {
                    "relative_set_path": "H4/2026-03-25/m3m/DJI_001",
                    "path_metadata": {"block_id": "H4"},
                    "extracted_metadata": {
                        "spatial_assignment": {
                            "block_counts": {"H4": 2, "H5": 2},
                            "point_count": 4,
                            "unmatched_point_count": 0,
                        },
                        "split_candidate": {
                            "blocks": ["H4", "H5"],
                            "candidate": True,
                            "overlap_ratio": 0.0,
                            "section_count": 2,
                            "sections": [
                                {
                                    "block_id": "H4",
                                    "end_index": 0,
                                    "percent": 50.0,
                                    "point_count": 2,
                                    "start_index": 0,
                                },
                                {
                                    "block_id": "H5",
                                    "end_index": 1,
                                    "percent": 50.0,
                                    "point_count": 2,
                                    "start_index": 1,
                                },
                            ],
                        },
                    },
                    "findings": [
                        {
                            "category": "split_candidate",
                            "priority": "medium",
                            "message": (
                                "ordered GPS evidence forms 2 contiguous block sections"
                            ),
                        }
                    ],
                }
            ]
        },
    }

    row = build_sorted_media_tag_mismatch_report(metadata_report)["rows"][0]

    assert row["split_candidate_blocks"] == "H4, H5"
    assert row["split_candidate_section_count"] == 2
    assert row["split_candidate_overlap_percent"] == 0.0
    assert row["split_candidate_sections"] == "H4: 2 pts (50.0%); H5: 2 pts (50.0%)"
    assert row["split_candidate_plan_status"] == "ready"
    assert row["review_action"] == "split_block"
    plan = json.loads(row["split_candidate_plan_json"])
    assert plan["relative_set_path"] == "H4/2026-03-25/m3m/DJI_001"
    assert plan["blocks"][0]["block_id"] == "H4"
    assert plan["blocks"][1]["block_id"] == "H5"
    assert plan["blocks"][0]["sidecar_relative_paths"] == [
        "H4/2026-03-25/m3m/DJI_001/DJI_001.MRK"
    ]
    assert plan["blocks"][1]["media_relative_paths"] == [
        "H4/2026-03-25/m3m/DJI_001/DJI_20260325150239_0002_D.JPG"
    ]
    assert row["finding_category"] == "split_candidate"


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


def test_sorted_media_metadata_report_supports_per_set_split_and_merge() -> None:
    """Parallel sorted runs can discover sets, build partials, and merge the final report."""

    sorted_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS"
    keys = [
        f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.JPG",
        f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.SRT",
        f"{sorted_prefix}/H5/2026-03-26/i360/Camera01/VID_20260326_120000_00_001.insv",
    ]
    listed_prefixes: list[str] = []

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        listed_prefixes.append(prefix)
        return [
            {"Key": key, "Size": index + 10, "ETag": f'"etag-{index}"'}
            for index, key in enumerate(keys)
            if key.startswith(prefix)
        ]

    options = MetadataReportOptions()
    set_paths = discover_sorted_media_metadata_sets(options, object_lister=fake_lister)
    h4_report = build_sorted_media_metadata_report_for_set(
        "H4/2026-03-25/m3m/DJI_001",
        options,
        object_lister=fake_lister,
    )
    h5_report = build_sorted_media_metadata_report_for_set(
        "H5/2026-03-26/i360/Camera01",
        options,
        object_lister=fake_lister,
    )
    merged = merge_sorted_media_metadata_reports([h5_report, h4_report], options)

    assert set_paths == [
        "H4/2026-03-25/m3m/DJI_001",
        "H5/2026-03-26/i360/Camera01",
    ]
    assert listed_prefixes == [
        sorted_prefix,
        f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/",
        f"{sorted_prefix}/H5/2026-03-26/i360/Camera01/",
    ]
    assert [item["key"] for item in h4_report["files"]] == keys[:2]
    assert [item["key"] for item in h5_report["files"]] == keys[2:]
    assert merged["summary"]["file_count"] == 3
    assert merged["summary"]["set_validation"]["set_count"] == 2
    assert [item["key"] for item in merged["files"]] == keys
    assert [
        item["relative_set_path"] for item in merged["set_validation"]["sets"]
    ] == set_paths


def test_sorted_media_metadata_report_for_set_filters_recursive_child_prefixes() -> None:
    """A set pod should not reprocess files owned by child set prefixes."""

    sorted_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS"
    direct_key = f"{sorted_prefix}/Cd/2025-12-17/m3m/DJI_0001.JPG"
    child_key = f"{sorted_prefix}/Cd/2025-12-17/m3m/images/DJI_0002.JPG"

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {"Key": key, "Size": index + 10, "ETag": f'"etag-{index}"'}
            for index, key in enumerate([direct_key, child_key])
            if key.startswith(prefix)
        ]

    parent_report = build_sorted_media_metadata_report_for_set(
        "Cd/2025-12-17/m3m",
        MetadataReportOptions(),
        object_lister=fake_lister,
    )
    child_report = build_sorted_media_metadata_report_for_set(
        "Cd/2025-12-17/m3m/images",
        MetadataReportOptions(),
        object_lister=fake_lister,
    )
    merged = merge_sorted_media_metadata_reports(
        [parent_report, child_report],
        MetadataReportOptions(),
    )

    assert [item["key"] for item in parent_report["files"]] == [direct_key]
    assert [item["key"] for item in child_report["files"]] == [child_key]
    assert [item["key"] for item in merged["files"]] == [direct_key, child_key]


def test_merge_sorted_media_metadata_reports_deduplicates_overlapping_partials() -> None:
    """Overlapping split reports should publish unique files and set rows."""

    sorted_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS"
    file_key = f"{sorted_prefix}/H4/2026-01-07/m3m/images/DJI_0001.JPG"
    set_path = "H4/2026-01-07/m3m/images"
    partial_report = {
        "files": [
            {
                "key": file_key,
                "extension": ".jpg",
                "role": "media",
                "media_kind": "image",
                "size": 10,
            }
        ],
        "set_validation": {
            "sets": [
                {
                    "relative_set_path": set_path,
                    "status": "needs_review",
                    "findings": [
                        {
                            "category": "spatial_discrepancy",
                            "priority": "medium",
                            "message": (
                                "sorted path block H4 differs from "
                                "GPS-suggested block H5"
                            ),
                        }
                    ],
                }
            ]
        },
    }

    merged = merge_sorted_media_metadata_reports(
        [partial_report, partial_report],
        MetadataReportOptions(),
    )

    assert merged["summary"]["file_count"] == 1
    assert merged["summary"]["set_validation"]["set_count"] == 1
    assert merged["summary"]["set_validation"]["review_needed_set_count"] == 1
    assert merged["summary"]["set_validation"]["by_finding_category"] == {
        "spatial_discrepancy": 1
    }
    assert [item["key"] for item in merged["files"]] == [file_key]
    assert [
        item["relative_set_path"] for item in merged["set_validation"]["sets"]
    ] == [set_path]


def test_build_sorted_media_metadata_report_records_extractor_outputs(
    tmp_path: Path,
) -> None:
    """Opt-in sorted reports persist bounded extractor outputs for local files."""

    tif_key = (
        "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2026-01-01/m3m/DJI_001/"
        "DJI_20260101120000_0001_MS_NIR.TIF"
    )
    video_key = (
        "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2026-01-01/i360/VID_001/"
        "VID_20260101_120000_00_001.mp4"
    )
    for key in (tif_key, video_key):
        local_path = tmp_path / key
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_text("fixture", encoding="utf-8")

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {"Key": tif_key, "Size": 30, "ETag": '"etag-tif"'},
            {"Key": video_key, "Size": 40, "ETag": '"etag-video"'},
        ]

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

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(
            record_extractor_outputs=True,
            extractor_local_root=str(tmp_path),
            parse_sidecar_content=False,
        ),
        object_lister=fake_lister,
        extractor_runner=fake_runner,
        rasterio_reader=lambda path: {"crs": "EPSG:4326", "name": path.name},
    )

    files = {item["file_name"]: item for item in report["files"]}
    assert [
        item["tool"]
        for item in files["DJI_20260101120000_0001_MS_NIR.TIF"]["extractor_outputs"]
    ] == ["exiftool", "gdalinfo", "rasterio"]
    assert [
        item["tool"] for item in files["VID_20260101_120000_00_001.mp4"]["extractor_outputs"]
    ] == ["exiftool", "ffprobe"]
    assert report["summary"]["extractor_outputs"] == {
        "by_status": {"succeeded": 5},
        "by_tool": {
            "exiftool": {"succeeded": 2},
            "ffprobe": {"succeeded": 1},
            "gdalinfo": {"succeeded": 1},
            "rasterio": {"succeeded": 1},
        },
        "output_count": 5,
    }


def test_build_sorted_media_metadata_report_flags_review_needed_sets() -> None:
    """Set-level validation identifies sorted groups with path or classification issues."""

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {
                "Key": "IHV_UPLOAD/_sorted_data/BLOCKS/OFFICE/unknown/README.txt",
                "Size": 10,
                "LastModified": "2026-03-23T19:14:33+00:00",
                "ETag": '"etag-1"',
            },
        ]

    report = build_sorted_media_metadata_report(object_lister=fake_lister)

    validation = report["set_validation"]
    assert report["summary"]["set_validation"]["review_needed_set_count"] == 1
    assert validation["by_finding_category"] == {
        "classification": 1,
        "path_metadata": 1,
    }
    assert validation["sets"][0]["status"] == "needs_review"
    assert validation["sets"][0]["findings"] == [
        {
            "category": "path_metadata",
            "message": "missing YYYY-MM-DD capture date in sorted path",
            "priority": "high",
        },
        {
            "category": "classification",
            "message": "could not classify media set from source or sampled object names",
            "priority": "high",
        },
    ]


def test_cli_metadata_report_writes_output(
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The metadata-report CLI writes a JSON report and prints only the summary."""
    output_path = tmp_path / "metadata-report.json"
    report = {
        "schema_version": 1,
        "source": {"bucket": "ihv-cenic", "prefix": "IHV_UPLOAD/_sorted_data/BLOCKS"},
        "summary": {"file_count": 0, "total_size": 0},
        "files": [],
    }

    monkeypatch.setattr(
        "map.ingestion.cli_report_commands.build_sorted_media_metadata_report",
        lambda _: report,
    )

    assert (
        ingestion_main(
            [
                "metadata-report",
                "--s3-uri",
                "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/",
                "--output",
                str(output_path),
                "--no-sidecar-content",
            ]
        )
        == 0
    )

    response = json.loads(capsys.readouterr().out)
    assert response["output"] == str(output_path)
    assert output_path.exists()


def test_sorted_media_metadata_preview_is_readable() -> None:
    """Dagster metadata should expose a human-readable sorted-media preview."""

    preview = sorted_media_metadata_preview(
        {
            "source": {"uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/"},
            "summary": {
                "by_media_kind": {"image": 2, "video": 1},
                "by_role": {"media": 2, "sidecar": 1},
                "file_count": 3,
                "media_sidecar_link_count": 1,
                "set_validation": {
                    "by_finding_category": {"classification": 1},
                    "ready_set_count": 1,
                    "review_needed_set_count": 1,
                    "set_count": 2,
                },
                "total_size": 1536,
            },
            "files": [
                {
                    "relative_path": (
                        "CREEK/2025-10-03/m3m/DJI_001/DJI_20251003120455_0383_D.JPG"
                    ),
                    "role": "media",
                    "media_kind": "image",
                    "sidecar_keys": [
                        "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/DJI_20251003120455_0383_D.SRT"
                    ],
                },
                {
                    "relative_path": (
                        "CREEK/2025-10-03/m3m/DJI_001/DJI_20251003120455_0383_D.SRT"
                    ),
                    "role": "sidecar",
                    "media_kind": "sidecar",
                    "paired_media_keys": [
                        "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/DJI_20251003120455_0383_D.JPG"
                    ],
                },
            ],
        }
    )

    assert "Sorted media metadata report" in preview
    assert "Files: 3" in preview
    assert "1.5 KiB" in preview
    assert "media: 2" in preview
    assert "Set validation" in preview
    assert "Needs review: 1" in preview
    assert "classification: 1" in preview
    assert "Sample files" in preview
