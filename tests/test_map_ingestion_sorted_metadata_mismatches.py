"""Tests for sorted-media metadata validation and mismatch artifacts."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from map.ingestion import metadata_set_validation, metadata_set_validation_findings
from map.ingestion.metadata_report import build_sorted_media_metadata_report
from map.ingestion.metadata_report_options import MetadataReportOptions
from map.ingestion.metadata_set_validation import build_sorted_set_validation
from map.ingestion.metadata_set_validation_findings import (
    SortedSetFindingContext,
    build_sorted_relation_findings,
    build_sorted_set_findings,
)
from map.ingestion.sorted_media_tag_mismatches import (
    build_sorted_media_tag_mismatch_report,
    write_sorted_media_tag_mismatch_reports,
)
from tests.map_ingestion_unsorted_report_support import h4_block_polygons


def test_sorted_set_validation_assembly_and_finding_owners_are_bounded() -> None:
    """Set assembly should remain separate from path and evidence review policy."""

    assert metadata_set_validation.__all__ == ["build_sorted_set_validation"]
    assert metadata_set_validation_findings.__all__ == [
        "SortedSetFindingContext",
        "build_sorted_relation_findings",
        "build_sorted_set_findings",
    ]
    for module in (metadata_set_validation, metadata_set_validation_findings):
        for name in ("classify_sorted_media_set", "is_route_boundary", "SortedMediaSet"):
            assert name not in module.__dict__

    findings = build_sorted_set_findings(
        SortedSetFindingContext(
            path_metadata={"block_id": "H4"},
            asset_class="drone_rgb_image",
            modality="image",
            classification_confidence="high",
            classification_reasons=(),
            extracted_metadata={
                "spatial_assignment": {
                    "block_id": "H5",
                    "assignment_confidence": "high",
                }
            },
        )
    )
    assert findings == [
        {
            "category": "spatial_discrepancy",
            "priority": "high",
            "message": "sorted path block H4 does not match GPS-assigned block H5",
        }
    ]


def test_sorted_relation_findings_own_combination_and_mixed_split_policy() -> None:
    """The sorted findings owner should render unresolved cross-set evidence."""

    findings = build_sorted_relation_findings(
        {
            "combination_candidates": [
                {
                    "block_id": "H5",
                    "lineage_tracking": {
                        "classification": "tracked_combination_pending_marker"
                    },
                }
            ],
            "mixed_combination_split_candidates": [{"candidate": True}],
        }
    )

    assert findings == [
        {
            "category": "combination_candidate",
            "priority": "medium",
            "message": "time-adjacent set footprints jointly cover block(s): H5",
        },
        {
            "category": "split_candidate",
            "priority": "medium",
            "message": (
                "set contributes to a time-adjacent combination while also covering "
                "another block"
            ),
        },
    ]


def test_sorted_relation_findings_accept_tracked_combinations() -> None:
    """Durable reciprocal markers should suppress combination review findings."""

    findings = build_sorted_relation_findings(
        {
            "combination_candidates": [
                {
                    "block_id": "H5",
                    "lineage_tracking": {"classification": "tracked_combination"},
                }
            ]
        }
    )

    assert findings == []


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


def test_build_sorted_media_metadata_report_flags_spatial_block_discrepancy() -> None:
    """Sorted reports compare GPS-derived block assignment with the folder block."""

    sorted_prefix = "IHV/SORTED/BLOCKS"
    media_key = f"{sorted_prefix}/H5/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.JPG"
    sidecar_key = f"{sorted_prefix}/H5/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.SRT"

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
            "[latitude: 38.488] [longitude: -122.412]\n"
            "2\n00:00:00,033 --> 00:00:00,066\n"
            "[latitude: 38.488] [longitude: -122.388]\n"
            "3\n00:00:00,066 --> 00:00:00,099\n"
            "[latitude: 38.512] [longitude: -122.388]\n"
            "4\n00:00:00,099 --> 00:00:00,132\n"
            "[latitude: 38.512] [longitude: -122.412]\n"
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
    assert extracted["sidecar_gps_summary"]["point_count"] == 4
    assert extracted["spatial_assignment"]["assignment_method"] == (
        "gps_footprint_contains_field_block"
    )
    assert extracted["capture_geometry"]["geometry_source"] == "sidecar_gps"
    assert sorted_set["findings"] == [
        {
            "category": "spatial_discrepancy",
            "message": "sorted path block H5 does not match GPS-assigned block H4",
            "priority": "high",
        }
    ]


def test_build_sorted_media_metadata_report_flags_split_candidate() -> None:
    """Nonadjacent contained blocks should be a split finding, not a move."""

    sorted_prefix = "IHV/SORTED/BLOCKS"
    media_key = f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.JPG"
    sidecar_key = f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.SRT"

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
            "[latitude: 38.488] [longitude: -122.452]\n"
            "2\n00:00:00,033 --> 00:00:00,066\n"
            "[latitude: 38.488] [longitude: -122.388]\n"
            "3\n00:00:00,066 --> 00:00:00,099\n"
            "[latitude: 38.512] [longitude: -122.388]\n"
            "4\n00:00:00,099 --> 00:00:00,132\n"
            "[latitude: 38.512] [longitude: -122.452]\n"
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
    assert extracted["spatial_assignment"]["assignment_method"] == (
        "multi_block_boundary_containment"
    )
    assert split_candidate["blocks"] == ["H4", "H5"]
    assert split_candidate["boundary_fit_only"] is True
    assert split_candidate["section_count"] == 0
    assert sorted_set["findings"][0]["category"] == "split_candidate"


def test_sorted_mini_metadata_ignores_big_route_boundary_fit() -> None:
    """Mini sorted sets should match field blocks, not Big-number M3M route boundaries."""

    sorted_prefix = "IHV/SORTED/BLOCKS"
    media_key = f"{sorted_prefix}/H5/2026-03-25/mini/DJI_001/DJI_20260325150238_0001_D.JPG"
    sidecar_key = f"{sorted_prefix}/H5/2026-03-25/mini/DJI_001/DJI_20260325150238_0001_D.SRT"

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
            "[latitude: 38.488] [longitude: -122.412]\n"
            "2\n00:00:00,033 --> 00:00:00,066\n"
            "[latitude: 38.488] [longitude: -122.388]\n"
            "3\n00:00:00,066 --> 00:00:00,099\n"
            "[latitude: 38.512] [longitude: -122.388]\n"
            "4\n00:00:00,099 --> 00:00:00,132\n"
            "[latitude: 38.512] [longitude: -122.412]\n"
        )

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(parse_sidecar_content=True),
        object_lister=fake_lister,
        sidecar_loader=fake_sidecar_loader,
        block_polygons={
            "Big 1/Still boundary": [
                [
                    (-122.43, 38.48),
                    (-122.38, 38.48),
                    (-122.38, 38.52),
                    (-122.43, 38.52),
                ]
            ],
            "H5": [
                [
                    (-122.41, 38.49),
                    (-122.39, 38.49),
                    (-122.39, 38.51),
                    (-122.41, 38.51),
                ]
            ],
        },
    )

    sorted_set = report["set_validation"]["sets"][0]
    spatial_assignment = sorted_set["extracted_metadata"]["spatial_assignment"]
    assert sorted_set["status"] == "ready"
    assert spatial_assignment["assignment_method"] == "gps_footprint_contains_field_block"
    assert spatial_assignment["block_id"] == "H5"
    assert spatial_assignment["boundary_fit"]["contained_route_boundaries"] == []


def test_sorted_set_validation_ignores_route_boundary_suggestion_as_move() -> None:
    """UgCS route-boundary fits are context, not sorted block move targets."""

    relative_parent = "H4/2026-03-25/m3m/DJI_001"
    validation = build_sorted_set_validation(
        "ihv-cenic",
        [
            {
                "key": (f"IHV/SORTED/BLOCKS/{relative_parent}/DJI_20260325150238_0001_D.JPG"),
                "relative_parent": relative_parent,
                "role": "media",
                "size": 30,
                "path_metadata": {
                    "block_id": "H4",
                    "capture_date": "2026-03-25",
                    "source": "m3m",
                    "set_name": "DJI_001",
                },
            }
        ],
        sorted_prefix="IHV/SORTED/BLOCKS",
        set_metadata_by_parent={
            relative_parent: {
                "classification": {
                    "asset_class": "drone_rgb_video",
                    "confidence": "needs_review",
                    "modality": "video",
                },
                "spatial_assignment": {
                    "assignment_confidence": "needs_review",
                    "assignment_method": "multi_block_gps_intersection",
                    "block_counts": {
                        "H4": 188,
                        "H5": 154,
                    },
                    "route_boundary_counts": {"Big 2/Still boundary": 344},
                    "block_id": None,
                    "point_count": 344,
                    "suggested_block_id": None,
                    "suggested_route_boundary_id": "Big 2/Still boundary",
                    "unmatched_point_count": 0,
                },
            }
        },
    )

    sorted_set = validation["sets"][0]
    assert validation["by_finding_category"] == {}
    assert validation["review_needed_set_count"] == 0
    assert sorted_set["status"] == "ready"
    assert sorted_set["findings"] == []


def test_sorted_media_tag_mismatch_reports_flatten_findings(tmp_path: Path) -> None:
    """Sorted mismatch artifacts should mirror needs-review set findings."""

    metadata_report = {
        "source": {
            "uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/",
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
                                "sorted path block H5 does not match GPS-assigned block H4"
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


def test_build_sorted_media_metadata_report_flags_review_needed_sets() -> None:
    """Set-level validation identifies sorted groups with path or classification issues."""

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {
                "Key": "IHV/SORTED/BLOCKS/OFFICE/unknown/README.txt",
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
