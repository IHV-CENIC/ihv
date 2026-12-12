"""Tests for map ingestion storage-location reports."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ingestion.storage import storage_locations
from ingestion.commands.cli import main as ingestion_main
from ingestion.storage.storage_locations import locate_report_storage


def test_storage_locations_has_no_report_writer_facade() -> None:
    """Keep report persistence on the shared CLI and Dagster writer owners."""

    assert "write_storage_location_report" not in storage_locations.__dict__


def test_storage_locations_include_raw_sorted_and_processed_paths() -> None:
    """Prepared reports locate source files, sorted copies, and derivative outputs."""

    report = locate_report_storage(_prepared_report(), report_uri="tmp/derivatives.json")

    assert report["summary"] == {
        "raw_file_count": 2,
        "set_count": 2,
        "skipped_set_count": 1,
        "sorted_location_count": 2,
        "processed_location_count": 1,
        "by_skip_reason": {"sorting_candidate_not_ready": 1},
        "by_processed_product_type": {"cog": 1},
    }
    assert report["raw_files"][0]["uri"] == (
        "s3://ihv-cenic/IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
        "DJI_20260325150238_0001_D.JPG"
    )
    assert report["sorted_locations"][0] == {
        "destination_key": (
            "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
        ),
        "destination_uri": (
            "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/"
            "DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
        ),
        "etag": "etag-jpg",
        "location_type": "sorted_copy",
        "set_id": "m3m-2026-03-25-dji-001",
        "source_key": (
            "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
        ),
        "source_uri": (
            "s3://ihv-cenic/IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
            "DJI_20260325150238_0001_D.JPG"
        ),
        "status": "planned",
    }
    assert report["processed_locations"] == [
        {
            "destination_prefix": (
                "IHV/PUBLISHED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/derivatives/cog/"
            ),
            "destination_uri": (
                "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2026-03-25/m3m/"
                "DJI_202603251450_001/derivatives/cog/"
            ),
            "job_id": "m3m-2026-03-25-dji-001::cog",
            "location_type": "processed_output",
            "product_name": "cog",
            "product_type": "cog",
            "required_tool": "gdal",
            "set_id": "m3m-2026-03-25-dji-001",
            "source_uri": (
                "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
            ),
            "status": "planned",
        }
    ]


def test_cli_storage_locations_writes_report(
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
) -> None:
    """The CLI writes a storage-location report for a prepared ingestion report."""

    report_path = tmp_path / "derivatives.json"
    output_path = tmp_path / "storage-locations.json"
    report_path.write_text(json.dumps(_prepared_report()), encoding="utf-8")

    assert (
        ingestion_main(
            [
                "storage-locations",
                "--report",
                str(report_path),
                "--output",
                str(output_path),
            ]
        )
        == 0
    )

    response = json.loads(capsys.readouterr().out)
    report = json.loads(output_path.read_text(encoding="utf-8"))
    assert response["output"] == str(output_path)
    assert response["summary"]["sorted_location_count"] == 2
    assert report["processed_locations"][0]["location_type"] == "processed_output"


def _prepared_report() -> dict[str, object]:
    """Build one prepared report with the two sets storage location reads."""

    return {
        "schema_version": 1,
        "source": {
            "bucket": "ihv-cenic",
            "prefix": "IHV_UPLOAD/_unsorted",
            "uri": "s3://ihv-cenic/IHV_UPLOAD/_unsorted/",
        },
        "summary": {"set_count": 2},
        "sets": [
            {
                "set_id": "m3m-2026-03-25-dji-001",
                "relative_set_path": "M3M/DJI_202603251450_001",
                "sorting_candidate": {
                    "destination_prefix": (
                        "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
                    ),
                    "destination_uri": (
                        "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
                    ),
                    "status": "ready",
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
                "set_id": "needs-review",
                "relative_set_path": "UNKNOWN/20260325",
                "sorting_candidate": {"status": "needs_review"},
                "files": [],
            },
        ],
        "derivative_jobs": [
            {
                "destination_prefix": (
                    "IHV/PUBLISHED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/derivatives/cog/"
                ),
                "destination_uri": (
                    "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2026-03-25/m3m/"
                    "DJI_202603251450_001/derivatives/cog/"
                ),
                "job_id": "m3m-2026-03-25-dji-001::cog",
                "product_name": "cog",
                "product_type": "cog",
                "required_tool": "gdal",
                "set_id": "m3m-2026-03-25-dji-001",
                "source_uri": (
                    "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
                ),
                "status": "planned",
            }
        ],
    }


def test_derivative_destination_uris_match_published_prefixes() -> None:
    """Keep split URI literals consistent with the product's actual destination."""
    for job in _prepared_report()["derivative_jobs"]:
        assert job["destination_prefix"].startswith("IHV/PUBLISHED/")
        assert job["destination_uri"] == "s3://ihv-cenic/" + job["destination_prefix"]
