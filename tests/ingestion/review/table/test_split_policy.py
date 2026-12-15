"""Review-table split expansion and suppression policy regressions."""

from __future__ import annotations

from ingestion.review.review_queue import build_unsorted_review_queue
from ingestion.review.table.artifacts import build_unsorted_review_table
from tests.support.map_ingestion_review_table_support import split_payload_report


def test_boundary_only_split_candidate_stays_visible_without_ordered_sections() -> None:
    """Boundary splits should stay marked even when section fan-out is unavailable."""

    item = {
        "set_id": "m3m-boundary-split",
        "relative_set_path": "M3M/DJI_202603141434_001",
        "classification": {"asset_class": "drone_rgb_video"},
        "sorting_candidate": {
            "status": "needs_review",
            "capture_date": "2026-03-14",
            "destination_uri": (
                "s3://ihv-cenic/IHV/SORTED/BLOCKS/_review/2026-03-14/m3m/DJI_202603141434_001/"
            ),
            "reasons": ["GPS footprint contains physically nonadjacent field blocks"],
        },
        "files": [],
        "extracted_metadata": {
            "source": "m3m",
            "spatial_assignment": {
                "assignment_confidence": "needs_review",
                "assignment_method": "multi_block_boundary_containment",
                "boundary_fit": {
                    "contained_field_blocks": ["B South", "H4"],
                },
            },
            "sidecar_gps_summary": {"point_count": 20},
            "split_candidate": {
                "action": "split_block",
                "blocks": ["B South", "H4"],
                "boundary_fit_only": True,
                "candidate": True,
                "message": (
                    "GPS footprint fully contains physically nonadjacent field blocks"
                ),
                "section_count": 0,
                "sections": [],
            },
        },
    }
    review_queue = build_unsorted_review_queue([item])
    table = build_unsorted_review_table(
        {
            "source": {"bucket": "ihv-cenic", "prefix": "IHV_UPLOAD/_unsorted"},
            "review_queue": review_queue,
            "sets": [item],
        }
    )

    assert review_queue[0]["categories"] == [
        "block_assignment_pending",
        "split_candidate",
    ]
    assert review_queue[0]["suggested_actions"][-1] == (
        "review the nonadjacent contained blocks and split them while preserving any linked "
        "combination candidate"
    )
    assert table["summary"]["split_row_count"] == 0
    assert table["rows"][0]["review_categories"] == (
        "block_assignment_pending, split_candidate"
    )
    assert table["rows"][0]["contained_field_blocks"] == '["B South","H4"]'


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
                        "s3://ihv-cenic/IHV/SORTED/BLOCKS/_review/"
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
                        "route_boundary_counts": {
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
        "combination_candidate_row_count": 0,
        "combination_candidate_source_set_count": 0,
        "mixed_combination_split_row_count": 0,
        "mixed_combination_split_source_set_count": 0,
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
                        "s3://ihv-cenic/IHV/SORTED/BLOCKS/_review/"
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
                    "destination_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/_review/",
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
                            "boundary_type": "vineyard_block",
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
