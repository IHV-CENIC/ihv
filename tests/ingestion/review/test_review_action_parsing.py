"""Review-action form and editable-sheet parsing policy regressions."""

from __future__ import annotations

from pathlib import Path

import pytest

from ingestion.review import review_decisions
from ingestion.review import review_sheet_decisions
from ingestion.review.review_decisions import parse_block_overrides, parse_set_id_list
from ingestion.review.review_sheet_decisions import ReviewSheetActions, parse_review_sheet
from tests.support.map_ingestion_review_action_support import write_review_sheet


def test_parse_form_inputs() -> None:
    """Dagster form text fields should accept common set-id formats."""

    assert parse_set_id_list("a\nb, c") == ["a", "b", "c"]
    assert parse_block_overrides('{"set-a": "H4"}') == {"set-a": "H4"}


def test_parse_missing_review_sheet_returns_typed_empty_actions() -> None:
    """Missing sheets should produce independent empty typed action collections."""

    assert parse_review_sheet(None) == ReviewSheetActions()


def test_parse_review_sheet_extracts_operator_decisions(tmp_path: Path) -> None:
    """Editable review-sheet rows should become approval/rejection inputs."""

    sheet = write_review_sheet(
        tmp_path / "review-table-decisions.csv",
        [
            "approve,H5,operator@example.com,checked GIS,m3m-2026-03-25-dji-001",
            "reject,,operator@example.com,bad upload,i360-2026-01-07-vid-022",
        ],
    )

    decisions = parse_review_sheet(sheet)

    assert decisions.approve_set_ids == ["m3m-2026-03-25-dji-001"]
    assert decisions.reject_set_ids == ["i360-2026-01-07-vid-022"]
    assert decisions.block_overrides == {"m3m-2026-03-25-dji-001": "H5"}
    assert decisions.review_notes["i360-2026-01-07-vid-022"] == "bad upload"


def test_parse_review_sheet_extracts_split_block_decisions(tmp_path: Path) -> None:
    """Editable review rows can request one destination copy per reviewed block."""

    sheet = write_review_sheet(
        tmp_path / "review-table-decisions.csv",
        [
            'split,"H4,H5",operator@example.com,mixed capture,m3m-2026-03-25-dji-001',
        ],
    )

    decisions = parse_review_sheet(sheet)

    assert decisions.approve_set_ids == [
        "m3m-2026-03-25-dji-001-split-h4",
        "m3m-2026-03-25-dji-001-split-h5",
    ]
    assert decisions.split_block_overrides == {"m3m-2026-03-25-dji-001": ["H4", "H5"]}
    assert decisions.block_overrides == {}


def test_parse_review_sheet_applies_set_block_and_tracks_ignore(
    tmp_path: Path,
) -> None:
    """Canonical block and ignore rows should retain their distinct effects."""

    sheet = tmp_path / "review-table-decisions.csv"
    sheet.write_text(
        "\n".join(
            [
                (
                    "review_action,reviewed_block_id,reviewed_by,review_notes,set_id,"
                    "relative_set_path,suggested_block_id"
                ),
                (
                    "set_block,H5,operator@example.com,looks right,m3m-2026-03-25-dji-001,"
                    "M3M/DJI_202603251450_001,H5"
                ),
                (
                    "ignore,,operator@example.com,not a set,i360-2026-01-07-vid-022,"
                    "I360/DCIM/Camera01/20260107_120100_022,"
                ),
                "",
            ]
        ),
        encoding="utf-8",
    )

    decisions = parse_review_sheet(sheet)

    assert decisions.approve_set_ids == []
    assert decisions.block_overrides == {"m3m-2026-03-25-dji-001": "H5"}
    assert decisions.ignored_set_ids == ["i360-2026-01-07-vid-022"]
    assert decisions.ignored_relative_set_paths == ["I360/DCIM/Camera01/20260107_120100_022"]


@pytest.mark.parametrize(
    ("action", "reviewed_block_id"),
    [
        ("accept", "H5"),
        ("approved", "H5"),
        ("reviewed", "H5"),
        ("ignored", ""),
        ("rejected", ""),
        ("", "H5"),
        ("block_override", "H5"),
        ("override_block", "H5"),
        ("split_blocks", "H4,H5"),
        ("split_block", "H4,H5"),
        ("APPROVE", "H5"),
        (" approve ", "H5"),
    ],
)
def test_parse_review_sheet_ignores_retired_action_tokens(
    tmp_path: Path,
    action: str,
    reviewed_block_id: str,
) -> None:
    """Migration-era tokens and blank-action inference must not change decisions."""

    sheet = write_review_sheet(
        tmp_path / f"{action or 'blank'}.csv",
        [f'{action},"{reviewed_block_id}",operator@example.com,,set-a'],
    )

    decisions = parse_review_sheet(sheet)

    assert decisions.approve_set_ids == []
    assert decisions.reject_set_ids == []
    assert decisions.ignored_set_ids == []
    assert decisions.block_overrides == {}
    assert decisions.split_block_overrides == {}


def test_review_sheet_parser_source_excludes_retired_action_vocabulary() -> None:
    """Keep compatibility collections and retired action literals out of the parser."""

    source = Path("ingestion/review/review_sheet_decisions.py").read_text(encoding="utf-8")

    assert ".strip().lower()" not in source
    for collection in (
        "APPROVE_ACTIONS",
        "IGNORE_ACTIONS",
        "REJECT_ACTIONS",
        "BLOCK_OVERRIDE_ACTIONS",
        "SPLIT_ACTIONS",
        "suggested_block_id",
    ):
        assert collection not in source
    for token in (
        "accept",
        "approved",
        "reviewed",
        "ignored",
        "rejected",
        "block_override",
        "override_block",
        "split_blocks",
        "split_block",
    ):
        assert f'"{token}"' not in source


def test_review_sheet_parser_has_one_direct_owner() -> None:
    """Keep editable CSV policy out of generic direct-form decision helpers."""

    assert "parse_review_sheet" not in review_decisions.__dict__
    assert review_sheet_decisions.__all__ == ["ReviewSheetActions", "parse_review_sheet"]
