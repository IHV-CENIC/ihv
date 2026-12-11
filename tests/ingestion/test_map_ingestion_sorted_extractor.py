"""Tests for the selected sorted-set full-media extractor report."""

from __future__ import annotations

from pathlib import Path

from ingestion.dagster.dagster_sorted_extractor_config import (
    map_sorted_extractor_run_config,
)
from ingestion.media.media_set_record_options import MediaInspectionReaders
from ingestion.sorting.sorted_metadata_report_options import MetadataReportOptions
from ingestion.sorting.sorted_extractor import build_selected_sorted_extractor_report

from tests.support.subprocess_test_support import RecordingTextCommandRunner


def test_selected_sorted_extractor_requires_a_selection() -> None:
    """The extractor job should stay inert until an operator names one set."""

    report = build_selected_sorted_extractor_report("", MetadataReportOptions())

    assert report["extractor_execution"] == {
        "apply": False,
        "reason": "selected_set_path is required",
        "status": "skipped",
    }


def test_selected_sorted_extractor_dagster_config_defaults_to_no_apply() -> None:
    """Launching the operator job without overrides must not download source media."""

    config = map_sorted_extractor_run_config()["ops"]["map_sorted_extractor"]["config"]

    assert config["apply_extraction"] is False
    assert config["selected_set_path"] == ""
    assert config["max_extractor_input_bytes"] == 1_000_000_000
    assert config["max_extractor_media_files"] == 0
    assert config["extractor_workers"] == 16


def test_selected_sorted_extractor_runs_source_files_without_derivatives(
    tmp_path: Path,
) -> None:
    """Selected extraction should cap source frames and avoid nested ODM products."""

    prefix = "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_001"
    first_key = f"{prefix}/DJI_20260108120000_0001_MS_NIR.TIF"
    second_key = f"{prefix}/DJI_20260108120001_0002_MS_NIR.TIF"
    derivative_key = f"{prefix}/derivatives/odm/odm_orthophoto/odm_orthophoto.tif"
    for key in (first_key, second_key, derivative_key):
        local_path = tmp_path / key
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_text("fixture", encoding="utf-8")

    def fake_lister(
        bucket: str,
        list_prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        assert list_prefix == f"{prefix}/"
        return [
            {"Key": first_key, "Size": 10, "ETag": '"first"'},
            {"Key": second_key, "Size": 11, "ETag": '"second"'},
            {"Key": derivative_key, "Size": 12, "ETag": '"derivative"'},
        ]

    runner = RecordingTextCommandRunner(stdout="[]")

    report = build_selected_sorted_extractor_report(
        "H4/2026-01-08/m3m/DJI_001",
        MetadataReportOptions(
            record_extractor_outputs=True,
            extractor_local_root=str(tmp_path),
            extractor_workers=2,
            max_extractor_media_files=2,
            parse_sidecar_content=False,
        ),
        object_lister=fake_lister,
        readers=MediaInspectionReaders(
            extractor_runner=runner, rasterio_reader=lambda _path: {"driver": "GTiff"}
        ),
    )

    assert {item["key"] for item in report["files"]} == {first_key, second_key}
    assert report["extractor_execution"]["source_only"] is True
    assert report["extractor_execution"]["extractor_outputs"]["output_count"] == 6
