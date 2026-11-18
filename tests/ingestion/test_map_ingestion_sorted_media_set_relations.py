"""Tests for sorted media set relation artifacts."""

from __future__ import annotations

import csv
import json

from ingestion.sorting.sorted_media_set_relations import (
    build_sorted_media_set_relation_report,
    write_sorted_media_set_relation_reports,
)


def test_relation_report_separates_combo_markers_and_true_duplicates(tmp_path) -> None:
    """Combination and duplicate review rows should not need the tag-mismatch artifact."""

    first = "Ce/2025-12-16/m3m/DJI_005"
    second = "Ce/2025-12-16/m3m/DJI_006"
    marker = {
        "content": "relation: combination\n",
        "file_name": "_COMBINED SET - continues Ce__DJI_006_.txt",
        "relation_type": "combination",
        "relative_set_path": first,
    }
    report = {
        "source": {"uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/"},
        "set_validation": {
            "sets": [
                {
                    "relative_set_path": first,
                    "path_metadata": {"block_id": "Ce"},
                    "extracted_metadata": {
                        "combination_candidates": [
                            {
                                "block_id": "Ce",
                                "member_relative_set_paths": [first, second],
                                "lineage_marker_plans": [marker],
                            }
                        ],
                        "duplicate_tracking": {
                            "classification": "true_duplicate",
                            "relative_set_paths": [first, "Cd/2025-12-16/m3m/DJI_005"],
                        },
                    },
                }
            ]
        },
    }

    built = build_sorted_media_set_relation_report(report)
    paths = write_sorted_media_set_relation_reports(
        report,
        tmp_path / "sorted-media-set-relations",
    )

    assert built["row_count"] == 2
    assert built["by_relation_type"] == {
        "combination": 1,
        "duplicate_tracking": 1,
    }
    combo = next(row for row in built["rows"] if row["relation_type"] == "combination")
    assert combo["review_action"] == "write_lineage_marker"
    assert json.loads(combo["marker_plan_json"])["relative_set_path"] == first
    duplicate = next(
        row for row in built["rows"] if row["relation_type"] == "duplicate_tracking"
    )
    assert duplicate["review_action"] == "review_true_duplicate"
    assert json.loads(paths["json"].read_text(encoding="utf-8")) == built
    with paths["csv"].open(encoding="utf-8", newline="") as handle:
        assert len(list(csv.DictReader(handle))) == 2
    assert "# Sorted Media Set Relations" in paths["md"].read_text(encoding="utf-8")


def test_relation_report_marks_present_combination_lineage_as_tracked() -> None:
    """A reciprocal marker-backed candidate should no longer request marker creation."""

    relative_path = "Ce/2025-12-16/m3m/DJI_005"
    marker = {
        "content": "relation: combination\n",
        "file_name": "_COMBINED SET - continues Ce__DJI_006_.txt",
        "relation_type": "combination",
        "relative_set_path": relative_path,
    }
    report = {
        "set_validation": {
            "sets": [
                {
                    "relative_set_path": relative_path,
                    "path_metadata": {"block_id": "Ce"},
                    "extracted_metadata": {
                        "combination_candidates": [
                            {
                                "block_id": "Ce",
                                "member_relative_set_paths": [relative_path],
                                "lineage_marker_plans": [marker],
                                "lineage_tracking": {
                                    "classification": "tracked_combination",
                                    "expected_marker_count": 1,
                                    "present_marker_count": 1,
                                    "missing_markers": [],
                                },
                            }
                        ]
                    },
                }
            ]
        }
    }

    built = build_sorted_media_set_relation_report(report)

    assert built["by_classification"] == {"tracked_combination": 1}
    assert built["rows"][0]["review_action"] == "none"
    assert built["rows"][0]["message"] == (
        "reciprocal combination lineage markers are present"
    )
