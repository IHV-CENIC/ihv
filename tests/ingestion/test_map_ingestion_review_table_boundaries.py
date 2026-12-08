"""Review-table orchestration, row-summary, and ownership-boundary regressions."""

from __future__ import annotations

from pathlib import Path

from ingestion.review import review_table_base_rows
from ingestion.review import review_table_rows
from ingestion.review.review_table import build_unsorted_review_table
from ingestion.review.review_table_base_rows import build_base_review_row
from tests.support.map_ingestion_review_table_support import (
    artifact_markdown,
    duplicate_ready_report,
    review_report,
)


def test_review_table_regressions_remain_split_by_direct_owner() -> None:
    """Prevent boundary, split-policy, and rendering coverage from recombining."""

    focused_modules = (
        Path("tests/ingestion/test_map_ingestion_review_table_boundaries.py"),
        Path("tests/ingestion/test_map_ingestion_review_table_split_policy.py"),
        Path("tests/ingestion/test_map_ingestion_review_table_rendering.py"),
    )
    support_module = Path("tests/support/map_ingestion_review_table_support.py")

    assert not Path("tests/test_map_ingestion_review_table.py").exists()
    assert all(module.exists() for module in focused_modules)
    assert all(
        len(module.read_text(encoding="utf-8").splitlines()) < 500
        for module in (*focused_modules, support_module)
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
    assert table["rows"][1]["best_fit_boundary_type"] == "vineyard_block"
    assert table["rows"][1]["best_fit_confidence"] == "high"
    assert table["rows"][1]["best_fit_identity_confidence"] == "high"
    assert table["rows"][1]["best_fit_identity"] == "100.0%"
    assert table["rows"][1]["best_fit_coverage_completeness"] == "complete"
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


def test_build_unsorted_review_table_tags_duplicate_set_ids(tmp_path) -> None:
    """Duplicate set IDs should be visible and get distinct review-row IDs."""

    table = build_unsorted_review_table(duplicate_ready_report())
    duplicate_rows = [row for row in table["rows"] if row["set_id"] == "m3m-ready"]

    assert [row["duplicate_set_index"] for row in duplicate_rows] == [1, 2]
    assert {row["duplicate_set_count"] for row in duplicate_rows} == {2}
    assert {row["duplicate_set_same_block"] for row in duplicate_rows} == {"yes"}
    assert {row["duplicate_set_block_id"] for row in duplicate_rows} == {"H4"}
    assert {row["duplicate_classification"] for row in duplicate_rows} == {
        "true_duplicate_candidate"
    }
    assert duplicate_rows[0]["review_row_id"] == "m3m-ready::path::M3M/DJI_202603251450_001"
    assert duplicate_rows[1]["review_row_id"] == "m3m-ready::path::M3M/DJI_202603251450_002"
    assert "M3M/DJI_202603251450_001" in duplicate_rows[0]["duplicate_set_paths"]

    markdown = artifact_markdown(duplicate_ready_report(), tmp_path)
    assert "| Priority | Set | Dupes |" in markdown
    assert "1/2 same block H4" in markdown
