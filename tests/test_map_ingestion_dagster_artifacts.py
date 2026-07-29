"""Regression coverage for Dagster file-backed artifacts and previews."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from map.ingestion import dagster_artifact_io
from map.ingestion.dagster_asset_payloads import (
    sorted_metadata_report_output,
    unsorted_intake_report_output,
)
from map.ingestion.dagster_outputs import (
    json_report_output,
    review_table_output,
    sorted_registration_output,
)
from map.ingestion.dagster_previews import (
    map_validation_reports_preview,
    sorted_media_registration_preview,
    unsorted_media_intake_preview,
)


def test_publish_local_artifacts_to_s3_copies_finished_reports(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Final local reports should be uploaded to the configured S3 reports root."""

    report = tmp_path / "unsorted-media-review-table.csv"
    report.write_text("set_id\nexample\n", encoding="utf-8")
    calls: list[list[str]] = []

    monkeypatch.setenv("MAP_AWS_CLI", "aws")
    monkeypatch.setattr(
        dagster_artifact_io,
        "_run_aws",
        lambda command, **_kwargs: calls.append(command),
    )

    published = dagster_artifact_io.publish_local_artifacts_to_s3(
        {"review_csv": report},
        "s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports",
    )

    assert published == {
        "review_csv": (
            "s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/"
            "unsorted-media-review-table.csv"
        )
    }
    assert calls == [
        [
            "aws",
            "s3",
            "cp",
            str(report),
            published["review_csv"],
            "--only-show-errors",
        ]
    ]


def test_asset_payload_report_helpers_write_json(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Moved Dagster payload helpers should preserve report option handling."""

    seen: dict[str, object] = {}

    def fake_sorted_report(options):
        seen["sorted_uri"] = options.uri
        seen["sorted_record_extractors"] = options.record_extractor_outputs
        seen["sorted_sample_every"] = options.embedded_gps_sample_every
        seen["sorted_skip_sidecar_embedded"] = options.skip_embedded_gps_when_sidecar_points
        seen["sorted_cache_root"] = options.embedded_gps_cache_root
        seen["sorted_set_cache_root"] = options.set_report_cache_root
        return {"summary": {"file_count": 1}, "files": []}

    def fake_unsorted_report(options):
        seen["unsorted_max_sets"] = options.max_sets
        seen["unsorted_local_root"] = options.extractor_local_root
        return {"summary": {"set_count": 2}, "sets": []}

    monkeypatch.setattr(
        "map.ingestion.metadata_report.build_sorted_media_metadata_report",
        fake_sorted_report,
    )
    monkeypatch.setattr(
        "map.ingestion.unsorted_intake.build_unsorted_media_intake_report",
        fake_unsorted_report,
    )

    sorted_path, sorted_report = sorted_metadata_report_output(
        {
            "s3_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/",
            "output_path": str(tmp_path / "sorted.json"),
            "embedded_gps_sample_every": 1,
            "skip_embedded_gps_when_sidecar_points": False,
            "embedded_gps_cache_root": "/tmp/embedded-gps-cache",
            "set_report_cache_root": "/tmp/sorted-set-report-cache",
            "record_extractor_outputs": True,
        }
    )
    unsorted_path, unsorted_report = unsorted_intake_report_output(
        {
            "s3_uri": "s3://ihv-cenic/IHV_UPLOAD/_unsorted/",
            "output_path": str(tmp_path / "unsorted.json"),
            "max_sets": 0,
            "extractor_local_root": "/mnt/ihv",
        }
    )

    assert seen == {
        "sorted_record_extractors": True,
        "sorted_cache_root": "/tmp/embedded-gps-cache",
        "sorted_sample_every": 1,
        "sorted_set_cache_root": "/tmp/sorted-set-report-cache",
        "sorted_skip_sidecar_embedded": False,
        "sorted_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/",
        "unsorted_local_root": "/mnt/ihv",
        "unsorted_max_sets": None,
    }
    assert json.loads(sorted_path.read_text(encoding="utf-8")) == sorted_report
    assert json.loads(unsorted_path.read_text(encoding="utf-8")) == unsorted_report


def test_validation_summary_helpers_read_file_backed_artifacts(tmp_path: Path) -> None:
    """Validation summary should not require Dagster filesystem IO outputs."""

    report_path = tmp_path / "report.json"
    report_path.write_text(
        json.dumps({"summary": {"file_count": 3}}),
        encoding="utf-8",
    )
    review_base = tmp_path / "review-table"
    review_base.with_suffix(".json").write_text(
        json.dumps({"summary": {"row_count": 2}}),
        encoding="utf-8",
    )
    review_base.with_suffix(".md").write_text("# Review\n", encoding="utf-8")
    store_root = tmp_path / "catalog-root"
    datasets = store_root / "catalog" / "datasets"
    reviews = store_root / "review_queue"
    datasets.mkdir(parents=True)
    reviews.mkdir()
    (datasets / "one.json").write_text("{}", encoding="utf-8")
    (reviews / "needs-review.json").write_text("{}", encoding="utf-8")

    report = json_report_output(str(report_path))
    review = review_table_output(str(review_base))
    registration = sorted_registration_output(str(store_root))

    assert report["summary"] == {"file_count": 3}
    assert review["summary"] == {"row_count": 2}
    assert review["preview"] == "# Review\n"
    assert registration["registered_count"] == 1
    assert registration["review_needed_count"] == 1
    assert json_report_output(str(tmp_path / "missing.json"))["missing"] is True


def test_sorted_registration_preview_is_readable() -> None:
    """Registration materialization metadata should summarize the catalog writes."""

    preview = sorted_media_registration_preview(
        {
            "source": {
                "bucket": "ihv-cenic",
                "prefix": "IHV/SORTED/BLOCKS",
                "object_count": 3,
                "set_count": 2,
            },
            "selected_set_count": 2,
            "registered_count": 2,
            "review_needed_count": 1,
            "registered_dataset_ids": ["drone-rgb-image-2025-10-03-creek"],
            "review_needed_dataset_ids": ["drone-rgb-image-office-unknown"],
        }
    )

    assert "Sorted media registration" in preview
    assert "s3://ihv-cenic/IHV/SORTED/BLOCKS/" in preview
    assert "Catalog root:" in preview
    assert "Registered: 2" in preview
    assert "Review datasets" in preview


def test_unsorted_media_intake_preview_is_readable() -> None:
    """Dagster metadata should expose a human-readable unsorted-intake preview."""

    preview = unsorted_media_intake_preview(
        {
            "source": {"uri": "s3://ihv-cenic/IHV_UPLOAD/_unsorted/"},
            "summary": {
                "by_asset_class": {"drone_multispectral": 1},
                "by_sorting_status": {"needs_review": 1},
                "object_count": 2,
                "set_count": 1,
                "total_size": 1536,
            },
            "sets": [
                {
                    "relative_set_path": "M3M/DJI_202603251450_001",
                    "classification": {"asset_class": "drone_multispectral"},
                    "sorting_candidate": {
                        "destination_prefix": (
                            "IHV/SORTED/BLOCKS/_review/2026-03-25/m3m/DJI_202603251450_001/"
                        ),
                        "reasons": ["block assignment requires GPS/GIS classification"],
                        "status": "needs_review",
                    },
                }
            ],
        }
    )

    assert "Unsorted media intake report" in preview
    assert "Objects: 2" in preview
    assert "1.5 KiB" in preview
    assert "drone_multispectral" in preview
    assert "M3M/DJI_202603251450_001" in preview


def test_validation_reports_preview_is_readable() -> None:
    """The Dagster validation job summary should point at the generated reports."""

    preview = map_validation_reports_preview(
        {
            "unsorted_intake": {
                "output_path": "/var/lib/map-ingestion/reports/unsorted.json",
                "summary": {
                    "object_count": 10,
                    "set_count": 4,
                    "review_queue": {"review_item_count": 4},
                },
            },
            "unsorted_review_table": {
                "markdown_path": "/var/lib/map-ingestion/reports/review.md",
                "summary": {"row_count": 4},
            },
            "sorted_metadata": {
                "output_path": "/var/lib/map-ingestion/reports/sorted.json",
                "summary": {"file_count": 12},
            },
            "sorted_registration": {
                "store_root": "/var/lib/map-ingestion/reports/catalog",
                "registered_count": 3,
                "review_needed_count": 1,
            },
        }
    )

    assert "Map validation reports" in preview
    assert "No S3 copy/tagging is performed" in preview
    assert "/var/lib/map-ingestion/reports/unsorted.json" in preview
    assert "/var/lib/map-ingestion/reports/review.md" in preview
    assert "Sorted validation catalog" in preview
