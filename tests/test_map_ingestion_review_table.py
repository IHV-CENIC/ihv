"""Tests for unsorted intake review-table artifacts."""

from __future__ import annotations

import copy
import csv
import json

from map.ingestion.review_table import (
    build_unsorted_review_table,
    render_review_table_markdown,
    write_unsorted_review_table_artifacts,
)


def review_report() -> dict[str, object]:
    """Return a compact report with one review row and one ready row."""

    return {
        "source": {"bucket": "ihv-cenic", "prefix": "IHV_UPLOAD/_unsorted"},
        "review_queue": [
            {
                "set_id": "i360-review",
                "priority": "normal",
                "categories": ["missing_gps", "block_assignment_pending"],
                "reasons": ["no GPS sidecar or embedded media points were parsed"],
            }
        ],
        "sets": [
            {
                "set_id": "i360-review",
                "relative_set_path": "I360/DCIM/Camera01/20260107_120100_022",
                "classification": {"asset_class": "i360_row_video"},
                "sorting_candidate": {
                    "status": "needs_review",
                    "destination_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/_review/",
                    "reasons": ["block assignment requires GPS/GIS classification"],
                },
                "files": [
                    {
                        "filename_metadata": {
                            "date_token": "20260107",
                            "time_token": "120100",
                        },
                        "media_kind": "video",
                        "role": "media",
                    }
                ],
                "extracted_metadata": {
                    "source": "i360",
                    "media_kind_counts": {"video": 1},
                    "sidecar_gps_summary": {"point_count": 0},
                    "embedded_gps_summary": {"point_count": 0},
                },
            },
            {
                "set_id": "m3m-ready",
                "relative_set_path": "M3M/DJI_202603251450_001",
                "classification": {"asset_class": "drone_multispectral"},
                "files": [
                    {
                        "filename_metadata": {
                            "date_token": "20260325",
                            "time_token": "145000",
                        },
                        "media_kind": "raster",
                        "role": "media",
                    },
                    {
                        "filename_metadata": {
                            "date_token": "20260325",
                            "time_token": "145030",
                        },
                        "media_kind": "raster",
                        "role": "media",
                    },
                ],
                "sorting_candidate": {
                    "status": "ready",
                    "block_id": "H4",
                    "destination_uri": (
                        "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H4/"
                        "2026-03-25/m3m/DJI_202603251450_001/"
                    ),
                    "reasons": [],
                },
                "extracted_metadata": {
                    "source": "m3m",
                    "media_kind_counts": {"raster": 2},
                    "spatial_assignment": {
                        "block_id": "H4",
                        "suggested_block_id": "H4",
                        "assignment_confidence": "high",
                        "best_fit": {
                            "block_id": "H4",
                            "boundary_kind": "field_block",
                            "confidence": "high",
                            "coverage_percent": 100.0,
                        },
                        "block_counts": {"H4": 3},
                    },
                    "sidecar_gps_summary": {
                        "first_point": [-122.4001, 38.5001],
                        "last_point": [-122.4003, 38.5003],
                        "point_count": 3,
                        "points": [
                            [-122.4001, 38.5001],
                            [-122.4002, 38.5002],
                            [-122.4003, 38.5003],
                        ],
                    },
                    "embedded_gps_summary": {"point_count": 0},
                    "altitude_summary": {
                        "altitude_count": 3,
                        "altitude_source": "sidecar_gps",
                        "average_altitude_m": 32.456,
                    },
                    "capture_geometry": {"geometry_source": "sidecar_gps"},
                },
            },
        ],
    }


def split_payload_report(
    *,
    set_id: str,
    source: str,
    relative_set_path: str,
    sections: list[str],
) -> dict[str, object]:
    """Return a compact report with a stale split-candidate payload."""

    block_counts = {block: sections.count(block) for block in sorted(set(sections))}
    return {
        "source": {"bucket": "ihv-cenic", "prefix": "IHV_UPLOAD/_unsorted"},
        "review_queue": [
            {
                "set_id": set_id,
                "priority": "high",
                "categories": ["ambiguous_block_assignment"],
                "reasons": ["GPS points intersect multiple blocks"],
            }
        ],
        "sets": [
            {
                "set_id": set_id,
                "relative_set_path": relative_set_path,
                "classification": {"asset_class": "drone_multispectral"},
                "sorting_candidate": {
                    "status": "needs_review",
                    "destination_uri": (
                        "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/_review/"
                        "2026-06-01/m3m/DJI_001/"
                    ),
                    "reasons": ["GPS points intersect multiple blocks"],
                },
                "files": [],
                "extracted_metadata": {
                    "source": source,
                    "media_kind_counts": {"raster": len(sections)},
                    "spatial_assignment": {
                        "assignment_confidence": "needs_review",
                        "assignment_method": "multi_block_gps_intersection",
                        "block_counts": block_counts,
                        "best_fit": {
                            "block_id": sections[0],
                            "boundary_kind": "field_block",
                            "confidence": "low",
                            "coverage_percent": 50.0,
                        },
                    },
                    "split_candidate": {
                        "action": "split_block",
                        "blocks": sorted(block_counts),
                        "block_counts": block_counts,
                        "candidate": True,
                        "message": "ordered GPS evidence forms split sections",
                        "point_count": len(sections),
                        "section_count": len(sections),
                        "sections": [
                            {"block_id": block, "point_count": 1}
                            for block in sections
                        ],
                    },
                },
            }
        ],
    }


def test_build_unsorted_review_table_sorts_and_summarizes_rows() -> None:
    """Review rows should be compact, sorted, and count ready versus review states."""

    table = build_unsorted_review_table(review_report())

    assert table["summary"] == {
        "ready_row_count": 1,
        "ready_source_set_count": 1,
        "review_row_count": 1,
        "review_source_set_count": 1,
        "row_count": 2,
        "source_set_count": 2,
        "multi_row_source_set_count": 0,
        "split_row_count": 0,
        "split_source_set_count": 0,
        "route_boundary_best_fit_row_count": 0,
        "route_boundary_best_fit_source_set_count": 0,
        "big_route_boundary_best_fit_row_count": 0,
        "big_route_boundary_best_fit_source_set_count": 0,
        "big_route_boundary_best_fit_rows_by_block": {},
        "big_route_boundary_best_fit_source_sets_by_block": {},
    }
    assert table["rows"][0]["set_id"] == "i360-review"
    assert table["rows"][0]["source_set_row_count"] == 1
    assert table["rows"][0]["source_set_row_index"] == 1
    assert table["rows"][0]["review_categories"] == ("missing_gps, block_assignment_pending")
    assert table["rows"][0]["source"] == "i360"
    assert table["rows"][0]["type"] == "360"
    assert table["rows"][0]["first_timestamp"] == "2026-01-07T12:01:00"
    assert table["rows"][0]["last_timestamp"] == "2026-01-07T12:01:00"
    assert table["rows"][1]["set_id"] == "m3m-ready"
    assert table["rows"][1]["source"] == "m3m"
    assert table["rows"][1]["type"] == "multispectral imgs"
    assert table["rows"][1]["first_timestamp"] == "2026-03-25T14:50:00"
    assert table["rows"][1]["last_timestamp"] == "2026-03-25T14:50:30"
    assert table["rows"][1]["suggested_block_id"] == "H4"
    assert table["rows"][1]["best_fit_block_id"] == "H4"
    assert table["rows"][1]["best_fit_kind"] == "field_block"
    assert table["rows"][1]["best_fit_confidence"] == "high"
    assert table["rows"][1]["best_fit_coverage"] == "100.0%"
    assert table["rows"][1]["block_counts"] == '{"H4":3}'
    assert table["rows"][1]["gps_point_count"] == 3
    assert table["rows"][1]["gps_source"] == "sidecar"
    assert table["rows"][1]["first_gps_lon"] == "-122.40010000"
    assert table["rows"][1]["first_gps_lat"] == "38.50010000"
    assert table["rows"][1]["last_gps_lon"] == "-122.40030000"
    assert table["rows"][1]["last_gps_lat"] == "38.50030000"
    assert table["rows"][1]["gps_sample_points"] == (
        "[[-122.4001,38.5001],[-122.4002,38.5002],[-122.4003,38.5003]]"
    )
    assert table["rows"][1]["average_altitude_m"] == "32.46"
    assert table["rows"][1]["capture_geometry"] == "sidecar_gps"


def test_build_unsorted_review_table_expands_split_candidate_rows() -> None:
    """Split candidates should produce one operator row per target field block."""

    report = {
        "source": {"bucket": "ihv-cenic", "prefix": "IHV_UPLOAD/_unsorted"},
        "review_queue": [
            {
                "set_id": "m3m-ng-split",
                "priority": "high",
                "categories": ["ambiguous_block_assignment"],
                "reasons": ["GPS points intersect multiple blocks"],
            }
        ],
        "sets": [
            {
                "set_id": "m3m-ng-split",
                "relative_set_path": "M3M/DJI_202603031519_004",
                "classification": {"asset_class": "drone_multispectral"},
                "sorting_candidate": {
                    "status": "needs_review",
                    "capture_date": "2026-03-03",
                    "source": "m3m",
                    "set_name": "DJI_202603031519_004",
                    "destination_uri": (
                        "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/_review/"
                        "2026-03-03/m3m/DJI_202603031519_004/"
                    ),
                    "reasons": ["GPS points intersect multiple blocks"],
                },
                "files": [],
                "extracted_metadata": {
                    "source": "m3m",
                    "media_kind_counts": {"image": 2, "raster": 8, "metadata": 4},
                    "spatial_assignment": {
                        "assignment_confidence": "needs_review",
                        "assignment_method": "multi_block_gps_intersection",
                        "block_counts": {
                            "Big 2/Still boundary": 385,
                            "Big 3/Still boundary": 76,
                            "G": 58,
                            "N": 379,
                        },
                        "suggested_block_id": "N",
                    },
                    "sidecar_gps_summary": {"point_count": 461},
                    "embedded_gps_summary": {"point_count": 0},
                    "split_candidate": {
                        "action": "split_block",
                        "blocks": ["G", "N"],
                        "candidate": True,
                        "duplicated_sidecar_file_count": 4,
                        "message": (
                            "ordered GPS evidence forms 2 contiguous block sections "
                            "suitable for split review: G: 58/437 (13.3%); "
                            "N: 379/437 (86.7%)"
                        ),
                        "route_boundary_block_counts": {
                            "Big 2/Still boundary": 385,
                            "Big 3/Still boundary": 76,
                        },
                        "route_boundary_point_count": 24,
                        "section_count": 2,
                        "shared_context": {
                            "block_counts": {"H2": 1},
                            "media_file_count": 5,
                            "point_count": 1,
                        },
                        "sections": [
                            {
                                "block_id": "G",
                                "end_file": (
                                    "M3M/DJI_202603031519_004/DJI_20260303152500_0058_D.JPG"
                                ),
                                "end_timestamp": "2026-03-03T15:25:00",
                                "media_file_count": 290,
                                "primary_media_file_count": 58,
                                "start_file": (
                                    "M3M/DJI_202603031519_004/DJI_20260303152225_0001_D.JPG"
                                ),
                                "start_timestamp": "2026-03-03T15:22:25",
                            },
                            {
                                "block_id": "N",
                                "end_file": (
                                    "M3M/DJI_202603031519_004/DJI_20260303154854_0461_D.JPG"
                                ),
                                "end_timestamp": "2026-03-03T15:48:54",
                                "media_file_count": 1895,
                                "primary_media_file_count": 379,
                                "start_file": (
                                    "M3M/DJI_202603031519_004/DJI_20260303152600_0059_D.JPG"
                                ),
                                "start_timestamp": "2026-03-03T15:26:00",
                            },
                        ],
                    },
                },
            }
        ],
    }

    table = build_unsorted_review_table(report)

    assert table["summary"] == {
        "ready_row_count": 0,
        "ready_source_set_count": 0,
        "review_row_count": 2,
        "review_source_set_count": 1,
        "row_count": 2,
        "source_set_count": 1,
        "multi_row_source_set_count": 1,
        "split_row_count": 2,
        "split_source_set_count": 1,
        "route_boundary_best_fit_row_count": 0,
        "route_boundary_best_fit_source_set_count": 0,
        "big_route_boundary_best_fit_row_count": 0,
        "big_route_boundary_best_fit_source_set_count": 0,
        "big_route_boundary_best_fit_rows_by_block": {},
        "big_route_boundary_best_fit_source_sets_by_block": {},
    }
    assert [row["split_block_id"] for row in table["rows"]] == ["G", "N"]
    assert [row["source_set_row_count"] for row in table["rows"]] == [2, 2]
    assert [row["source_set_row_index"] for row in table["rows"]] == [1, 2]
    assert table["rows"][0]["review_row_id"] == "m3m-ng-split::split::G"
    assert table["rows"][0]["destination_uri"].endswith(
        "/BLOCKS/G/2026-03-03/m3m/DJI_202603031519_004/"
    )
    assert table["rows"][0]["split_end_timestamp"] == "2026-03-03T15:25:00"
    assert table["rows"][1]["split_start_file"].endswith("DJI_20260303152600_0059_D.JPG")
    assert table["rows"][1]["split_duplicated_sidecar_file_count"] == 4
    assert table["rows"][1]["split_shared_context_blocks"] == '{"H2":1}'
    assert table["rows"][1]["split_shared_context_media_file_count"] == 5


def test_build_unsorted_review_table_keys_repeated_split_sections_by_index() -> None:
    """Repeated target blocks in one split candidate should not share row IDs."""

    report = {
        "source": {"bucket": "ihv-cenic", "prefix": "IHV_UPLOAD/_unsorted"},
        "review_queue": [
            {
                "set_id": "m3m-revisit-split",
                "priority": "high",
                "categories": ["ambiguous_block_assignment"],
                "reasons": ["GPS points intersect multiple blocks"],
            }
        ],
        "sets": [
            {
                "set_id": "m3m-revisit-split",
                "relative_set_path": "M3M/DJI_202603031519_004",
                "classification": {"asset_class": "drone_multispectral"},
                "sorting_candidate": {
                    "status": "needs_review",
                    "destination_uri": (
                        "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/_review/"
                        "2026-03-03/m3m/DJI_202603031519_004/"
                    ),
                    "reasons": ["GPS points intersect multiple blocks"],
                },
                "files": [],
                "extracted_metadata": {
                    "source": "m3m",
                    "media_kind_counts": {"image": 2},
                    "spatial_assignment": {
                        "assignment_confidence": "needs_review",
                        "assignment_method": "multi_block_gps_intersection",
                        "block_counts": {"G": 10, "N": 10},
                        "suggested_block_id": "N",
                    },
                    "split_candidate": {
                        "action": "split_block",
                        "blocks": ["G", "N"],
                        "candidate": True,
                        "message": "ordered GPS evidence forms split sections",
                        "section_count": 3,
                        "sections": [
                            {"block_id": "G", "point_count": 5},
                            {"block_id": "N", "point_count": 10},
                            {"block_id": "G", "point_count": 5},
                        ],
                    },
                },
            }
        ],
    }

    table = build_unsorted_review_table(report)

    assert [row["review_row_id"] for row in table["rows"]] == [
        "m3m-revisit-split::split::001::G",
        "m3m-revisit-split::split::N",
        "m3m-revisit-split::split::003::G",
    ]
    assert [row["source_set_row_count"] for row in table["rows"]] == [3, 3, 3]
    assert [row["source_set_row_index"] for row in table["rows"]] == [1, 2, 3]


def test_build_unsorted_review_table_keeps_route_boundary_split_payload_single_row() -> None:
    """Route-boundary flights should not expand repeated field blocks into split rows."""

    report = {
        "source": {"bucket": "ihv-cenic", "prefix": "IHV_UPLOAD/_unsorted"},
        "review_queue": [
            {
                "set_id": "m3m-big-route-split",
                "priority": "high",
                "categories": ["ambiguous_block_assignment"],
                "reasons": ["GPS points intersect multiple blocks"],
            }
        ],
        "sets": [
            {
                "set_id": "m3m-big-route-split",
                "relative_set_path": "M3M/DJI_202605271438_005",
                "classification": {"asset_class": "drone_multispectral"},
                "sorting_candidate": {
                    "status": "needs_review",
                    "destination_uri": (
                        "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/_review/"
                        "2026-05-27/m3m/DJI_202605271438_005/"
                    ),
                    "reasons": ["GPS points intersect multiple blocks"],
                },
                "files": [],
                "extracted_metadata": {
                    "source": "m3m",
                    "media_kind_counts": {"raster": 10},
                    "spatial_assignment": {
                        "assignment_confidence": "needs_review",
                        "assignment_method": "dominant_route_boundary",
                        "block_counts": {
                            "Big 2/Still boundary": 1,
                            "Big 3/Still boundary": 208,
                        },
                        "best_fit": {
                            "block_id": "Big 3/Still boundary",
                            "boundary_kind": "route_boundary",
                            "confidence": "high",
                            "coverage_percent": 99.5,
                        },
                    },
                    "split_candidate": {
                        "action": "split_block",
                        "blocks": ["G", "F", "E"],
                        "candidate": True,
                        "message": "ordered GPS evidence forms split sections",
                        "route_boundary_block_counts": {
                            "Big 2/Still boundary": 1,
                            "Big 3/Still boundary": 208,
                        },
                        "route_boundary_point_count": 209,
                        "section_count": 3,
                        "sections": [
                            {"block_id": "G", "point_count": 1},
                            {"block_id": "F", "point_count": 1},
                            {"block_id": "E", "point_count": 1},
                        ],
                    },
                },
            }
        ],
    }

    table = build_unsorted_review_table(report)
    markdown = render_review_table_markdown(table)

    assert table["summary"]["row_count"] == 1
    assert table["summary"]["source_set_count"] == 1
    assert table["summary"]["multi_row_source_set_count"] == 0
    assert table["summary"]["split_row_count"] == 0
    assert table["summary"]["split_source_set_count"] == 0
    assert table["summary"]["big_route_boundary_best_fit_row_count"] == 1
    assert table["summary"]["big_route_boundary_best_fit_source_set_count"] == 1
    assert table["summary"]["big_route_boundary_best_fit_rows_by_block"] == {
        "Big 3/Still boundary": 1
    }
    assert table["summary"]["big_route_boundary_best_fit_source_sets_by_block"] == {
        "Big 3/Still boundary": 1
    }
    assert table["rows"][0]["review_row_id"] == "m3m-big-route-split"
    assert table["rows"][0]["source_set_row_count"] == 1
    assert table["rows"][0]["source_set_row_index"] == 1
    assert table["rows"][0]["split_action"] == ""
    assert "Big route-boundary best fits: 1 row / 1 source set" in markdown
    assert "Big 3/Still boundary: 1 row / 1 source set" in markdown


def test_build_unsorted_review_table_suppresses_i360_split_payload() -> None:
    """I360 stale split payloads should stay one review row."""

    table = build_unsorted_review_table(
        split_payload_report(
            set_id="i360-scan-pattern",
            source="i360",
            relative_set_path="I360/20260602_120557_001",
            sections=["Cc", "Cb"],
        )
    )

    assert table["summary"]["row_count"] == 1
    assert table["summary"]["source_set_count"] == 1
    assert table["summary"]["split_row_count"] == 0
    assert table["summary"]["split_source_set_count"] == 0
    assert table["rows"][0]["review_row_id"] == "i360-scan-pattern"
    assert table["rows"][0]["source"] == "i360"
    assert table["rows"][0]["split_action"] == ""


def test_build_unsorted_review_table_suppresses_more_than_three_split_sections() -> None:
    """Repeated scan-pattern sections should not become many split rows."""

    table = build_unsorted_review_table(
        split_payload_report(
            set_id="m3m-scan-pattern",
            source="m3m",
            relative_set_path="M3M/DJI_202606191438_004",
            sections=["P", "E", "F", "G"],
        )
    )

    assert table["summary"]["row_count"] == 1
    assert table["summary"]["source_set_count"] == 1
    assert table["summary"]["split_row_count"] == 0
    assert table["summary"]["split_source_set_count"] == 0
    assert table["rows"][0]["review_row_id"] == "m3m-scan-pattern"
    assert table["rows"][0]["source"] == "m3m"
    assert table["rows"][0]["split_action"] == ""


def test_build_unsorted_review_table_suppresses_dominant_split_payload() -> None:
    """Stale split payloads with >95% one-block fit should stay one review row."""

    report = {
        "source": {"bucket": "ihv-cenic", "prefix": "IHV_UPLOAD/_unsorted"},
        "review_queue": [
            {
                "set_id": "i360-dominant",
                "priority": "high",
                "categories": ["ambiguous_block_assignment"],
                "reasons": ["GPS points intersect multiple blocks"],
            }
        ],
        "sets": [
            {
                "set_id": "i360-dominant",
                "relative_set_path": "I360/DCIM/Camera01/20260524_132030_006",
                "classification": {"asset_class": "i360_row_video"},
                "sorting_candidate": {
                    "status": "needs_review",
                    "destination_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/_review/",
                },
                "files": [],
                "extracted_metadata": {
                    "source": "i360",
                    "spatial_assignment": {
                        "assignment_confidence": "needs_review",
                        "assignment_method": "multi_block_gps_intersection",
                        "block_counts": {"Cb": 5, "Cc": 491},
                        "best_fit": {
                            "block_id": "Cc",
                            "boundary_kind": "field_block",
                            "confidence": "high",
                            "coverage_percent": 98.2,
                        },
                    },
                    "split_candidate": {
                        "action": "split_block",
                        "block_counts": {"Cb": 5, "Cc": 491},
                        "blocks": ["Cb", "Cc"],
                        "candidate": True,
                        "matched_point_count": 496,
                        "point_count": 500,
                        "section_count": 11,
                        "sections": [
                            {"block_id": "Cc", "point_count": 391},
                            {"block_id": "Cb", "point_count": 1},
                        ],
                    },
                },
            }
        ],
    }

    table = build_unsorted_review_table(report)

    assert table["summary"]["row_count"] == 1
    assert table["rows"][0]["review_row_id"] == "i360-dominant"
    assert table["rows"][0]["split_action"] == ""
    assert table["rows"][0]["best_fit_block_id"] == "Cc"


def test_build_unsorted_review_table_tags_duplicate_set_ids() -> None:
    """Duplicate set IDs should be visible and get distinct review-row IDs."""

    report = _duplicate_ready_report()

    table = build_unsorted_review_table(report)
    duplicate_rows = [row for row in table["rows"] if row["set_id"] == "m3m-ready"]

    assert [row["duplicate_set_index"] for row in duplicate_rows] == [1, 2]
    assert {row["duplicate_set_count"] for row in duplicate_rows} == {2}
    assert {row["duplicate_set_same_block"] for row in duplicate_rows} == {"yes"}
    assert {row["duplicate_set_block_id"] for row in duplicate_rows} == {"H4"}
    assert duplicate_rows[0]["review_row_id"] == "m3m-ready::path::M3M/DJI_202603251450_001"
    assert duplicate_rows[1]["review_row_id"] == "m3m-ready::path::M3M/DJI_202603251450_002"
    assert "M3M/DJI_202603251450_001" in duplicate_rows[0]["duplicate_set_paths"]
    markdown = render_review_table_markdown(table)
    assert "| Priority | Set | Dupes |" in markdown
    assert "1/2 same block H4" in markdown


def test_render_review_table_markdown_is_dagster_preview_friendly() -> None:
    """Markdown output should include summary counts and a compact table."""

    markdown = render_review_table_markdown(
        build_unsorted_review_table(review_report()),
        row_limit=1,
    )

    assert "# Unsorted Media Review Table" in markdown
    assert "1st timestamp" in markdown
    assert "Needs review: 1" in markdown
    assert "I360/DCIM/Camera01/20260107_120100_022" in markdown
    assert "Showing 1 of 2 rows" in markdown


def test_write_unsorted_review_table_preserves_duplicate_row_decisions(tmp_path) -> None:
    """Existing decisions should be keyed by duplicate-specific review-row IDs."""

    report_path = tmp_path / "report.json"
    decisions_path = tmp_path / "review-table-decisions.csv"
    report_path.write_text(json.dumps(_duplicate_ready_report()), encoding="utf-8")
    decisions_path.write_text(
        "\n".join(
            [
                (
                    "review_action,reviewed_block_id,reviewed_by,review_notes,"
                    "review_row_id,set_id,relative_set_path"
                ),
                (
                    "approve,H4,operator@example.com,first copy,"
                    "m3m-ready::path::M3M/DJI_202603251450_001,m3m-ready,"
                    "M3M/DJI_202603251450_001"
                ),
                (
                    "approve,H4,operator@example.com,second copy,"
                    "m3m-ready::path::M3M/DJI_202603251450_002,m3m-ready,"
                    "M3M/DJI_202603251450_002"
                ),
                "",
            ]
        ),
        encoding="utf-8",
    )

    write_unsorted_review_table_artifacts(report_path, tmp_path / "review-table")

    rows = [
        row
        for row in csv.DictReader(decisions_path.read_text(encoding="utf-8").splitlines())
        if row["set_id"] == "m3m-ready"
    ]
    assert [row["review_notes"] for row in rows] == ["first copy", "second copy"]


def test_write_unsorted_review_table_artifacts(tmp_path) -> None:
    """The artifact writer should produce Markdown, CSV, and JSON review files."""

    report_path = tmp_path / "report.json"
    report_path.write_text(json.dumps(review_report()), encoding="utf-8")

    result = write_unsorted_review_table_artifacts(
        report_path,
        tmp_path / "review-table",
    )

    assert result["summary"]["row_count"] == 2
    assert (tmp_path / "review-table.md").exists()
    assert (tmp_path / "review-table.csv").exists()
    assert (tmp_path / "review-table-decisions.csv").exists()
    decisions_text = (tmp_path / "review-table-decisions.csv").read_text(encoding="utf-8")
    assert (
        "source_set_id,source_set_row_count,source_set_row_index,"
        "relative_set_path,duplicate_set_count,duplicate_set_index,"
        "duplicate_set_same_block,duplicate_set_block_id,duplicate_set_paths"
    ) in decisions_text
    assert "gps_sample_points,average_altitude_m,capture_geometry" in decisions_text
    assert '"[[-122.4001,38.5001],[-122.4002,38.5002],[-122.4003,38.5003]]"' in (
        decisions_text
    )
    table = json.loads((tmp_path / "review-table.json").read_text(encoding="utf-8"))
    assert table["rows"][0]["set_id"] == "i360-review"


def test_write_unsorted_review_table_preserves_existing_decisions(tmp_path) -> None:
    """Refreshing the review sheet should keep operator-entered decisions."""

    report_path = tmp_path / "report.json"
    decisions_path = tmp_path / "review-table-decisions.csv"
    report_path.write_text(json.dumps(review_report()), encoding="utf-8")
    decisions_path.write_text(
        "\n".join(
            [
                "review_action,reviewed_block_id,reviewed_by,review_notes,set_id",
                "approve,H5,operator@example.com,confirmed from GIS,i360-review",
                "",
            ]
        ),
        encoding="utf-8",
    )

    write_unsorted_review_table_artifacts(report_path, tmp_path / "review-table")

    text = decisions_path.read_text(encoding="utf-8")
    assert "approve,H5,operator@example.com,confirmed from GIS" in text


def test_write_unsorted_review_table_filters_exact_ignored_paths(tmp_path) -> None:
    """Ignore decisions should suppress only the exact reviewed set path."""

    report = review_report()
    report["sets"].append(
        {
            **report["sets"][0],
            "set_id": "i360-child",
            "relative_set_path": "I360/DCIM/Camera01/20260107_120100_022/child",
        }
    )
    report_path = tmp_path / "report.json"
    decisions_path = tmp_path / "review-table-decisions.csv"
    report_path.write_text(json.dumps(report), encoding="utf-8")
    decisions_path.write_text(
        "\n".join(
            [
                (
                    "review_action,reviewed_block_id,reviewed_by,review_notes,set_id,"
                    "relative_set_path"
                ),
                (
                    "ignore,,operator@example.com,not a set,i360-review,"
                    "I360/DCIM/Camera01/20260107_120100_022"
                ),
                "",
            ]
        ),
        encoding="utf-8",
    )

    result = write_unsorted_review_table_artifacts(report_path, tmp_path / "review-table")

    table = json.loads((tmp_path / "review-table.json").read_text(encoding="utf-8"))
    decisions_text = decisions_path.read_text(encoding="utf-8")
    decision_rows = list(csv.DictReader(decisions_text.splitlines()))
    assert result["summary"]["row_count"] == 2
    assert "I360/DCIM/Camera01/20260107_120100_022,360" not in (
        (tmp_path / "review-table.csv").read_text(encoding="utf-8")
    )
    assert table["rows"][0]["relative_set_path"] == (
        "I360/DCIM/Camera01/20260107_120100_022/child"
    )
    assert any(
        row["review_action"] == "ignore"
        and row["reviewed_by"] == "operator@example.com"
        and row["set_id"] == "i360-review"
        and row["relative_set_path"] == "I360/DCIM/Camera01/20260107_120100_022"
        for row in decision_rows
    )


def _duplicate_ready_report() -> dict[str, object]:
    """Return the base report with one ready set duplicated under the same accepted block."""

    report = copy.deepcopy(review_report())
    duplicate = copy.deepcopy(report["sets"][1])
    duplicate["relative_set_path"] = "M3M/DJI_202603251450_002"
    report["sets"].append(duplicate)
    return report
