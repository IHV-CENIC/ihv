"""Tests for the optional Dagster entrypoint in the map-ingestion package."""

from __future__ import annotations

import json
from pathlib import Path

from map.ingestion.dagster_config import (
    map_validation_reports_run_config as _map_validation_reports_run_config,
    unsorted_media_review_table_run_config as _unsorted_media_review_table_run_config,
    unsorted_review_intake_defaults as _unsorted_review_intake_defaults,
)
from map.ingestion.dagster_defs import load_definitions
from map.ingestion.dagster_outputs import (
    json_report_output as _json_report_output,
    review_table_output as _review_table_output,
    sorted_registration_output as _sorted_registration_output,
)
from map.ingestion.dagster_previews import (
    map_validation_reports_preview as _map_validation_reports_preview,
    sorted_media_registration_preview as _sorted_media_registration_preview,
)


def test_dagster_definitions_are_available_when_dagster_is_installed() -> None:
    """Keep Dagster optional for tests while validating the definitions entrypoint."""

    try:
        definitions = load_definitions()
    except RuntimeError as exc:
        assert "Dagster is not installed" in str(exc)
    else:
        assert definitions is not None
        assert definitions.get_job_def("map_validation_reports_job") is not None
        assert definitions.get_job_def("map_unsorted_media_review_table_job") is not None
        assert definitions.get_job_def("map_unsorted_media_review_actions_job") is not None
        assert definitions.get_job_def("map_sorted_media_metadata_report_job") is not None
        job_names = {job.name for job in definitions.get_repository_def().get_all_jobs()}
        assert "map_unsorted_media_intake_job" not in job_names
        assert "map_register_sorted_media_scan_job" not in job_names
        assert "map_ingestion_pipeline_job" not in job_names


def test_dagster_schedules_default_to_running_when_available() -> None:
    """Scheduled cluster reports should survive fresh Dagster instance state."""

    try:
        definitions = load_definitions()
    except RuntimeError as exc:
        assert "Dagster is not installed" in str(exc)
    else:
        repo = definitions.get_repository_def()
        statuses = {
            schedule.name: getattr(schedule.default_status, "name", None)
            for schedule in repo.schedule_defs
        }
        cron_schedules = {
            schedule.name: schedule.cron_schedule
            for schedule in repo.schedule_defs
        }
        assert statuses["map_unsorted_media_review_table_schedule"] == "RUNNING"
        assert statuses["map_sorted_media_metadata_report_schedule"] == "RUNNING"
        assert cron_schedules["map_unsorted_media_review_table_schedule"] == "0 4 * * *"
        assert cron_schedules["map_sorted_media_metadata_report_schedule"] == "0 3 * * *"


def test_dagster_assets_are_split_into_operator_groups() -> None:
    """The asset UI should not put every operator action in the default group."""

    try:
        definitions = load_definitions()
    except RuntimeError as exc:
        assert "Dagster is not installed" in str(exc)
    else:
        asset_graph = definitions.get_repository_def().asset_graph
        groups = {
            group: {
                key.to_user_string()
                for key in asset_graph.asset_keys_for_group(group)
            }
            for group in asset_graph.all_group_names
        }
        assert "default" not in groups
        assert groups["unsorted_review"] == {
            "map_unsorted_media_intake",
            "map_unsorted_media_review_table",
        }
        assert groups["sorted_registration"] == {"map_register_sorted_media_scan"}
        assert groups["sorted_metadata"] == {"map_sorted_media_metadata_report"}
        assert groups["validation_reports"] == {"map_validation_reports_summary"}
        assert groups["review_actions"] == {"map_unsorted_media_review_actions"}


def test_unsorted_review_table_run_config_is_zero_config_ready() -> None:
    """The review-table job should materialize report and table artifacts together."""

    run_config = _unsorted_media_review_table_run_config()

    assert set(run_config["ops"]) == {
        "map_unsorted_media_intake",
        "map_unsorted_media_review_table",
    }
    intake = run_config["ops"]["map_unsorted_media_intake"]["config"]
    assert intake["max_sets"] == 0
    assert intake["max_sidecar_bytes"] == 4_000_000
    assert intake["parse_sidecar_content"] is True
    assert intake["parse_embedded_gps_content"] is True
    assert intake["max_embedded_gps_files_per_set"] == 1
    assert intake["max_embedded_gps_sets"] == 12
    assert intake["max_embedded_gps_media_bytes"] == 5_000_000_000
    assert intake["block_kml_dir"] == "/var/lib/map-ingestion/gis/IHV-current.kmz"
    assert intake["output_path"].endswith("unsorted-media-intake-full.json")
    review = run_config["ops"]["map_unsorted_media_review_table"]["config"]
    assert review["output_base_path"].endswith("unsorted-media-review-table")


def test_unsorted_review_asset_defaults_parse_gps_evidence() -> None:
    """Materializing the unsorted review asset directly should be review-useful."""

    defaults = _unsorted_review_intake_defaults()

    assert defaults["max_sets"] == 0
    assert defaults["max_sidecar_bytes"] == 4_000_000
    assert defaults["parse_sidecar_content"] is True
    assert defaults["parse_embedded_gps_content"] is True
    assert defaults["max_embedded_gps_files_per_set"] == 1
    assert defaults["max_embedded_gps_sets"] == 12
    assert defaults["max_embedded_gps_media_bytes"] == 5_000_000_000
    assert defaults["block_kml_dir"] == "/var/lib/map-ingestion/gis/IHV-current.kmz"


def test_validation_reports_job_is_zero_config_ready() -> None:
    """The Dagster validation job should be launchable directly from the UI."""

    run_config = _map_validation_reports_run_config()

    assert set(run_config["ops"]) == {
        "map_register_sorted_media_scan",
        "map_sorted_media_metadata_report",
        "map_unsorted_media_intake",
        "map_unsorted_media_review_table",
    }
    sorted_metadata = run_config["ops"]["map_sorted_media_metadata_report"]["config"]
    unsorted = run_config["ops"]["map_unsorted_media_intake"]["config"]
    registration = run_config["ops"]["map_register_sorted_media_scan"]["config"]
    review_table = run_config["ops"]["map_unsorted_media_review_table"]["config"]
    assert sorted_metadata["output_path"].endswith("sorted-media-metadata-report-full.json")
    assert sorted_metadata["parse_sidecar_content"] is False
    assert unsorted["output_path"].endswith("unsorted-media-intake-full.json")
    assert unsorted["max_sets"] == 0
    assert unsorted["max_sidecar_bytes"] == 4_000_000
    assert unsorted["parse_embedded_gps_content"] is True
    assert unsorted["max_embedded_gps_files_per_set"] == 1
    assert unsorted["max_embedded_gps_sets"] == 12
    assert unsorted["max_embedded_gps_media_bytes"] == 5_000_000_000
    assert registration["store_root"].endswith("sorted-validation-catalog")
    assert registration["max_sets"] == 0
    assert review_table["output_base_path"].endswith("unsorted-media-review-table")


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

    report = _json_report_output(str(report_path))
    review = _review_table_output(str(review_base))
    registration = _sorted_registration_output(str(store_root))

    assert report["summary"] == {"file_count": 3}
    assert review["summary"] == {"row_count": 2}
    assert review["preview"] == "# Review\n"
    assert registration["registered_count"] == 1
    assert registration["review_needed_count"] == 1
    assert _json_report_output(str(tmp_path / "missing.json"))["missing"] is True


def test_sorted_registration_preview_is_readable() -> None:
    """Registration materialization metadata should summarize the catalog writes."""

    preview = _sorted_media_registration_preview({
        "source": {
            "bucket": "ihv-cenic",
            "prefix": "IHV_UPLOAD/_sorted_data/BLOCKS",
            "object_count": 3,
            "set_count": 2,
        },
        "selected_set_count": 2,
        "registered_count": 2,
        "review_needed_count": 1,
        "registered_dataset_ids": ["drone-rgb-image-2025-10-03-creek"],
        "review_needed_dataset_ids": ["drone-rgb-image-office-unknown"],
    })

    assert "Sorted media registration" in preview
    assert "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/" in preview
    assert "Catalog root:" in preview
    assert "Registered: 2" in preview
    assert "Review datasets" in preview


def test_validation_reports_preview_is_readable() -> None:
    """The Dagster validation job summary should point at the generated reports."""

    preview = _map_validation_reports_preview({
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
    })

    assert "Map validation reports" in preview
    assert "No S3 copy/tagging is performed" in preview
    assert "/var/lib/map-ingestion/reports/unsorted.json" in preview
    assert "/var/lib/map-ingestion/reports/review.md" in preview
    assert "Sorted validation catalog" in preview
