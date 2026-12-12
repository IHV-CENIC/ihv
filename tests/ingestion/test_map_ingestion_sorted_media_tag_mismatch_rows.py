"""Tests for flattened sorted-media mismatch row construction."""

from __future__ import annotations

import json

from ingestion.sorting.mismatch import report as sorted_media_tag_mismatches
from ingestion.sorting.mismatch import report_values as sorted_media_tag_mismatch_values
from ingestion.sorting.mismatch.report import (
    _sorted_tag_mismatch_rows as sorted_tag_mismatch_rows,
)


def test_sorted_mismatch_values_only_publish_report_cell_formatting() -> None:
    """Generic value coercion should stay on the shared normalization owner."""

    assert "mapping_value" not in sorted_media_tag_mismatches.__dict__
    assert "format_percent" not in sorted_media_tag_mismatches.__dict__
    assert set(sorted_media_tag_mismatches.__all__) == {
        "build_sorted_media_tag_mismatch_report",
        "write_sorted_media_tag_mismatch_reports",
    }
    assert "Config" not in sorted_media_tag_mismatch_values.__dict__
    assert set(sorted_media_tag_mismatch_values.__all__) == {
        "block_counts",
        "block_percentages",
        "count_for_block",
        "format_percent",
        "percent",
        "percent_for_block",
        "ratio_percent",
        "split_candidate_blocks",
        "split_candidate_sections",
    }


def test_sorted_tag_mismatch_rows_include_split_candidate_details() -> None:
    """Flattened mismatch rows should expose split-candidate report details."""

    metadata_report = {
        "summary": {"set_validation": {"review_needed_set_count": 1}},
        "files": [
            {
                "relative_parent": "H4/2026-03-25/m3m/DJI_001",
                "relative_path": ("H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.JPG"),
                "role": "media",
                "filename_metadata": {"point_index": 1},
            },
            {
                "relative_parent": "H4/2026-03-25/m3m/DJI_001",
                "relative_path": ("H4/2026-03-25/m3m/DJI_001/DJI_20260325150239_0002_D.JPG"),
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
                                    "route_footprint": {"target_boundary_contained": True},
                                },
                                {
                                    "block_id": "H5",
                                    "end_index": 1,
                                    "percent": 50.0,
                                    "point_count": 2,
                                    "start_index": 1,
                                    "route_footprint": {"target_boundary_contained": True},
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

    row = sorted_tag_mismatch_rows(metadata_report)[0]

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


def test_sorted_tag_mismatch_rows_exclude_combination_only_findings() -> None:
    """A path-correct combo relation belongs in validation, not the mismatch report."""

    report = {
        "set_validation": {
            "sets": [
                {
                    "relative_set_path": "Ce/2025-12-16/m3m/DJI_006",
                    "path_metadata": {"block_id": "Ce"},
                    "extracted_metadata": {
                        "spatial_assignment": {
                            "suggested_block_id": "Ce",
                        }
                    },
                    "findings": [
                        {
                            "category": "combination_candidate",
                            "priority": "medium",
                            "message": "adjacent sets jointly cover Ce",
                        }
                    ],
                }
            ]
        }
    }

    assert sorted_tag_mismatch_rows(report) == []
