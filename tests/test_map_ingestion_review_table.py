"""Tests for unsorted intake review-table rows and Markdown rendering."""

from __future__ import annotations

from map.ingestion import review_table_base_rows, review_table_rows
from map.ingestion.review_table import build_unsorted_review_table
from map.ingestion.review_table_base_rows import build_base_review_row
from map.ingestion.review_table_rendering import render_review_table_markdown
from test_map_ingestion_review_table_support import (
    duplicate_ready_report,
    review_report,
    split_payload_report,
)


def test_review_table_base_row_and_orchestration_owners_are_bounded() -> None:
    """Base evidence should stay separate from duplicate and split orchestration."""

    assert review_table_base_rows.__all__ == ["build_base_review_row"]
    assert set(review_table_rows.__all__) == {
        "REVIEW_TABLE_COLUMNS",
        "build_review_rows",
    }
    for module in (review_table_base_rows, review_table_rows):
        for name in (
            "build_review_gps_cells",
            "duplicate_set_contexts",
            "split_review_rows",
        ):
            assert name not in module.__dict__

    report = review_report()
    base_row = build_base_review_row(report["sets"][0], {}, None)
    assert base_row["source"] == "i360"
    assert base_row["type"] == "360"
    assert base_row["split_action"] == ""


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

    report = duplicate_ready_report()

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
