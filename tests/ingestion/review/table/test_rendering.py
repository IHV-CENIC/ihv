"""Review-table Markdown rendering and route-boundary summary regressions."""

from __future__ import annotations

from ingestion.review.table.artifacts import build_unsorted_review_table
import copy

from tests.support.map_ingestion_review_table_support import artifact_markdown, review_report


def test_build_unsorted_review_table_keeps_route_boundary_split_payload_single_row(
    tmp_path,
) -> None:
    """Route-boundary flights should render one row instead of field-block split rows."""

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
                        "s3://ihv-cenic/IHV/SORTED/BLOCKS/_review/"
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
                        "route_boundary_counts": {
                            "Big 2/Still boundary": 1,
                            "Big 3/Still boundary": 208,
                        },
                        "best_fit": {
                            "route_boundary_id": "Big 3/Still boundary",
                            "boundary_type": "ugcs_route_boundary",
                            "confidence": "high",
                            "coverage_percent": 99.5,
                        },
                    },
                    "split_candidate": {
                        "action": "split_block",
                        "blocks": ["G", "F", "E"],
                        "candidate": True,
                        "message": "ordered GPS evidence forms split sections",
                        "route_boundary_counts": {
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
    markdown = artifact_markdown(report, tmp_path)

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
    assert "Big 3: 1 row / 1 source set" in markdown
    assert "Big 3/Still boundary" not in markdown


def test_complete_review_table_preview_is_dagster_friendly(tmp_path) -> None:
    """Markdown output should include summary counts and a compact table."""

    report = review_report()
    for i in range(19):
        item = copy.deepcopy(report["sets"][1])
        item["set_id"] = f"ready-{i}"
        item["relative_set_path"] += f"-{i}"
        report["sets"].append(item)
    markdown = artifact_markdown(report, tmp_path, preview=True)

    assert "# Unsorted Media Review Table" in markdown
    assert "1st timestamp" in markdown
    assert "Needs review: 1" in markdown
    assert "I360/DCIM/Camera01/20260107_120100_022" in markdown
    assert "Showing 20 of 21 rows" in markdown
