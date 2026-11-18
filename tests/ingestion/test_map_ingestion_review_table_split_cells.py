"""Tests for split-candidate review-table cell serialization."""

from __future__ import annotations

from importlib import import_module

from ingestion.review.review_table_split_cells import (
    SPLIT_REVIEW_TABLE_COLUMNS,
    empty_split_cells,
    split_section_cells,
)


def test_empty_split_cells_covers_every_split_column() -> None:
    """Non-split rows should provide blank values for the full split schema."""

    cells = empty_split_cells()

    assert list(cells) == SPLIT_REVIEW_TABLE_COLUMNS
    assert set(cells.values()) == {""}


def test_split_section_cells_serializes_section_and_shared_context() -> None:
    """A split section should retain its timing, counts, and shared evidence cells."""

    cells = split_section_cells(
        {
            "action": "split_block",
            "section_count": 2,
            "duplicated_sidecar_file_count": 3,
            "route_boundary_point_count": 4,
        },
        {
            "start_file": "start.JPG",
            "start_timestamp": "2026-03-03T15:00:00",
            "end_file": "end.JPG",
            "end_timestamp": "2026-03-03T15:01:00",
            "media_file_count": 10,
            "primary_media_file_count": 5,
        },
        {"block_counts": {"H2": 1}, "media_file_count": 2, "point_count": 1},
        "G, N",
        '{"Big 2/Still boundary":5}',
        2,
        "N",
    )

    assert cells == {
        "split_action": "split_block",
        "split_block_id": "N",
        "split_blocks": "G, N",
        "split_section_index": 2,
        "split_section_count": 2,
        "split_start_file": "start.JPG",
        "split_start_timestamp": "2026-03-03T15:00:00",
        "split_end_file": "end.JPG",
        "split_end_timestamp": "2026-03-03T15:01:00",
        "split_media_file_count": 10,
        "split_primary_media_file_count": 5,
        "split_shared_context_blocks": '{"H2":1}',
        "split_shared_context_media_file_count": 2,
        "split_shared_context_point_count": 1,
        "split_duplicated_sidecar_file_count": 3,
        "split_route_boundary_blocks": '{"Big 2/Still boundary":5}',
        "split_route_boundary_point_count": 4,
    }


def test_split_row_owner_does_not_reexport_cell_helpers() -> None:
    """Complete row routing keeps shared split-cell helpers private."""

    module = import_module("ingestion.review.review_table_rows")

    assert module.__all__ == ["REVIEW_TABLE_COLUMNS", "build_review_rows"]
    assert not hasattr(module, "SPLIT_REVIEW_TABLE_COLUMNS")
    assert not hasattr(module, "empty_split_cells")
    assert not hasattr(module, "split_section_cells")
