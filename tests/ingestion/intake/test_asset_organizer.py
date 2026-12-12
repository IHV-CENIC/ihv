"""Tests for canonical asset organization reports."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ingestion.intake import asset_organizer
from ingestion.intake.asset_organizer import organize_unsorted_report_assets
from ingestion.commands.cli import main as ingestion_main
from ingestion.sorting.approval.manifests import build_sorting_approval_plan


def test_asset_organizer_exposes_only_organization_operations() -> None:
    """The organizer should not re-export report and candidate helpers."""

    for name in (
        "DEFAULT_ROOT",
        "report_set_id",
        "report_source_bucket",
        "ready_sorting_candidate",
        "sorted_set_prefix",
        "stripped_text",
        "write_asset_organization_report",
        "write_json",
    ):
        assert name not in asset_organizer.__dict__
    assert set(asset_organizer.__all__) == {
        "build_asset_organization_report",
        "organize_unsorted_report_assets",
    }


def test_asset_organizer_writes_canonical_sorted_destinations() -> None:
    """Ready candidates are rewritten to the canonical IHV/SORTED/BLOCKS layout."""

    report = organize_unsorted_report_assets(_intake_report())
    media_set = report["sets"][0]
    candidate = media_set["sorting_candidate"]
    expected_prefix = "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"

    assert candidate["destination_prefix"] == expected_prefix
    assert candidate["destination_uri"] == f"s3://ihv-cenic/{expected_prefix}"
    assert candidate["canonical_layout"] == {
        "layout": "IHV/SORTED/BLOCKS",
        "root": "IHV",
    }
    assert media_set["extracted_metadata"]["asset_organization"] == {
        "destination_prefix": expected_prefix,
        "layout": "IHV/SORTED/BLOCKS",
        "operation_count": 2,
        "root": "IHV",
    }
    assert report["summary"]["asset_organization"] == {
        "by_skip_reason": {"sorting_candidate_not_ready": 1},
        "layout": "IHV/SORTED/BLOCKS",
        "operation_count": 2,
        "organized_set_count": 1,
        "root": "IHV",
        "set_count": 2,
        "skipped_set_count": 1,
    }

    approval = build_sorting_approval_plan(
        report,
        approved_set_ids=["m3m-2026-03-25-dji-001"],
        generated_at="2026-06-15T12:00:00+00:00",
    )

    assert approval["approval_candidates"][0]["destination"]["prefix"] == expected_prefix
    assert (
        approval["approval_candidates"][0]["copy_operations"][0]["destination_key"]
        == f"{expected_prefix}DJI_20260325150238_0001_D.JPG"
    )


def test_cli_asset_organize_writes_report(
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
) -> None:
    """The CLI exposes asset organization as a report-to-report path."""

    report_path = tmp_path / "unsorted-intake.json"
    output_path = tmp_path / "asset-organized.json"
    report_path.write_text(json.dumps(_intake_report()), encoding="utf-8")

    assert (
        ingestion_main(
            [
                "asset-organize",
                "--report",
                str(report_path),
                "--output",
                str(output_path),
            ]
        )
        == 0
    )

    response = json.loads(capsys.readouterr().out)
    organized = json.loads(output_path.read_text(encoding="utf-8"))
    assert response["output"] == str(output_path)
    assert response["summary"]["asset_organization"]["organized_set_count"] == 1
    assert organized["sets"][0]["sorting_candidate"]["destination_prefix"].startswith(
        "IHV/SORTED/BLOCKS/H4/"
    )


def _intake_report() -> dict[str, object]:
    """Build one unsorted intake report covering several media sets."""

    return {
        "schema_version": 1,
        "source": {
            "bucket": "ihv-cenic",
            "prefix": "IHV_UPLOAD/_unsorted",
            "uri": "s3://ihv-cenic/IHV_UPLOAD/_unsorted/",
        },
        "summary": {
            "by_sorting_status": {"needs_review": 1, "ready": 1},
            "review_queue": {"review_item_count": 1},
            "set_count": 2,
        },
        "review_queue": [
            {
                "categories": ["block_assignment_pending"],
                "set_id": "i360-2026-01-07-vid-022",
            }
        ],
        "sets": [
            {
                "set_id": "m3m-2026-03-25-dji-001",
                "relative_set_path": "M3M/DJI_202603251450_001",
                "object_count": 2,
                "total_size": 30,
                "sorting_candidate": {
                    "block_id": "H4",
                    "capture_date": "2026-03-25",
                    "destination_prefix": (
                        "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
                    ),
                    "destination_uri": (
                        "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
                    ),
                    "reasons": [],
                    "set_name": "DJI_202603251450_001",
                    "source": "m3m",
                    "status": "ready",
                },
                "extracted_metadata": {
                    "block_id": "H4",
                    "capture_date": "2026-03-25",
                    "set_name": "DJI_202603251450_001",
                    "source": "m3m",
                },
                "files": [
                    {
                        "etag": "etag-jpg",
                        "file_name": "DJI_20260325150238_0001_D.JPG",
                        "key": (
                            "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
                            "DJI_20260325150238_0001_D.JPG"
                        ),
                        "relative_path": (
                            "M3M/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
                        ),
                        "size": 20,
                        "uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_unsorted/M3M/"
                            "DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
                        ),
                    },
                    {
                        "etag": "etag-srt",
                        "file_name": "DJI_20260325150238_0001_F_point0.SRT",
                        "key": (
                            "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
                            "DJI_20260325150238_0001_F_point0.SRT"
                        ),
                        "relative_path": (
                            "M3M/DJI_202603251450_001/DJI_20260325150238_0001_F_point0.SRT"
                        ),
                        "size": 10,
                        "uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_unsorted/M3M/"
                            "DJI_202603251450_001/"
                            "DJI_20260325150238_0001_F_point0.SRT"
                        ),
                    },
                ],
            },
            {
                "set_id": "i360-2026-01-07-vid-022",
                "relative_set_path": "I360/DCIM/Camera01/20260107_120100_022",
                "classification": {
                    "asset_class": "i360_row_video",
                    "confidence": "needs_review",
                    "modality": "i360",
                    "reasons": [],
                },
                "sorting_candidate": {
                    "block_id": None,
                    "capture_date": "2026-01-07",
                    "reasons": ["block assignment requires GPS/GIS classification"],
                    "status": "needs_review",
                },
                "extracted_metadata": {
                    "capture_date": "2026-01-07",
                    "source": "i360",
                },
                "files": [],
            },
        ],
    }
