"""Tests for unsorted intake review-table artifacts."""

from __future__ import annotations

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


def test_build_unsorted_review_table_sorts_and_summarizes_rows() -> None:
    """Review rows should be compact, sorted, and count ready versus review states."""

    table = build_unsorted_review_table(review_report())

    assert table["summary"] == {
        "ready_row_count": 1,
        "review_row_count": 1,
        "row_count": 2,
    }
    assert table["rows"][0]["set_id"] == "i360-review"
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
    assert "relative_set_path,source,type,first_timestamp,last_timestamp,asset_class" in (
        decisions_text
    )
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
    assert result["summary"]["row_count"] == 2
    assert "I360/DCIM/Camera01/20260107_120100_022,360" not in (
        (tmp_path / "review-table.csv").read_text(encoding="utf-8")
    )
    assert table["rows"][0]["relative_set_path"] == (
        "I360/DCIM/Camera01/20260107_120100_022/child"
    )
    assert "ignore,,operator@example.com,not a set,,i360-review" in decisions_text
