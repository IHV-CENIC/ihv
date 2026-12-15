"""Tests for unsorted intake review-table artifact persistence."""

from __future__ import annotations

import csv
import json

import pytest

from ingestion.review.table.artifacts import write_unsorted_review_table_artifacts
from tests.support.map_ingestion_review_table_support import (
    duplicate_ready_report,
    review_report,
)


def test_write_unsorted_review_table_preserves_duplicate_row_decisions(tmp_path) -> None:
    """Existing decisions should be keyed by duplicate-specific review-row IDs."""

    report_path = tmp_path / "report.json"
    decisions_path = tmp_path / "review-table-decisions.csv"
    report_path.write_text(json.dumps(duplicate_ready_report()), encoding="utf-8")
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
        "duplicate_set_same_block,duplicate_set_block_id,duplicate_classification,"
        "duplicate_set_paths"
    ) in decisions_text
    assert "gps_sample_points,average_altitude_m,capture_geometry" in decisions_text
    assert '"[[-122.4001,38.5001],[-122.4002,38.5002],[-122.4003,38.5003]]"' in (
        decisions_text
    )
    table = json.loads((tmp_path / "review-table.json").read_text(encoding="utf-8"))
    assert table["rows"][0]["set_id"] == "i360-review"


def test_write_unsorted_review_table_ignores_path_key_decisions(tmp_path) -> None:
    """Refreshing the review sheet should ignore path-qualified legacy decisions."""

    report_path = tmp_path / "report.json"
    decisions_path = tmp_path / "review-table-decisions.csv"
    report_path.write_text(json.dumps(review_report()), encoding="utf-8")
    decisions_path.write_text(
        "\n".join(
            [
                (
                    "review_action,reviewed_block_id,reviewed_by,review_notes,set_id,"
                    "relative_set_path"
                ),
                (
                    "approve,H5,operator@example.com,confirmed from GIS,i360-review,"
                    "I360/DCIM/Camera01/20260107_120100_022"
                ),
                "",
            ]
        ),
        encoding="utf-8",
    )

    write_unsorted_review_table_artifacts(report_path, tmp_path / "review-table")

    text = decisions_path.read_text(encoding="utf-8")
    assert "approve,H5,operator@example.com,confirmed from GIS" not in text


def test_write_unsorted_review_table_ignores_set_only_legacy_decisions(tmp_path) -> None:
    """Ambiguous set-id-only decisions should not apply to refreshed rows."""

    report_path = tmp_path / "report.json"
    decisions_path = tmp_path / "review-table-decisions.csv"
    report_path.write_text(json.dumps(review_report()), encoding="utf-8")
    decisions_path.write_text(
        "\n".join(
            [
                "review_action,reviewed_block_id,reviewed_by,review_notes,set_id",
                "approve,H5,operator@example.com,ambiguous,i360-review",
                "",
            ]
        ),
        encoding="utf-8",
    )

    write_unsorted_review_table_artifacts(report_path, tmp_path / "review-table")

    rows = list(csv.DictReader(decisions_path.read_text(encoding="utf-8").splitlines()))
    review_row = next(row for row in rows if row["set_id"] == "i360-review")
    assert review_row["review_action"] == ""


@pytest.mark.parametrize(
    ("action", "expected_row_count", "parent_is_visible"),
    [("ignore", 2, False), ("IGNORE", 3, True), (" ignore ", 3, True)],
)
def test_write_unsorted_review_table_honors_only_exact_ignore_action(
    tmp_path,
    action: str,
    expected_row_count: int,
    parent_is_visible: bool,
) -> None:
    """Only canonical ``ignore`` should suppress an exact reviewed set path."""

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
                    "review_action,reviewed_block_id,reviewed_by,review_notes,review_row_id,"
                    "set_id,relative_set_path"
                ),
                f"{action},,operator@example.com,not a set,i360-review,i360-review,"
                "I360/DCIM/Camera01/20260107_120100_022",
                "",
            ]
        ),
        encoding="utf-8",
    )

    result = write_unsorted_review_table_artifacts(report_path, tmp_path / "review-table")

    table = json.loads((tmp_path / "review-table.json").read_text(encoding="utf-8"))
    decisions_text = decisions_path.read_text(encoding="utf-8")
    decision_rows = list(csv.DictReader(decisions_text.splitlines()))
    relative_paths = [row["relative_set_path"] for row in table["rows"]]
    assert result["summary"]["row_count"] == expected_row_count
    assert ("I360/DCIM/Camera01/20260107_120100_022" in relative_paths) is parent_is_visible
    assert any(
        row["review_action"] == action
        and row["reviewed_by"] == "operator@example.com"
        and row["set_id"] == "i360-review"
        and row["relative_set_path"] == "I360/DCIM/Camera01/20260107_120100_022"
        for row in decision_rows
    )
