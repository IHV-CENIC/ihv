"""Tests for the optional Dagster entrypoint in the map-ingestion package."""

from __future__ import annotations

from map.ingestion.dagster_defs import (
    _map_ingestion_pipeline_preview,
    _map_ingestion_pipeline_run_config,
    _map_validation_reports_preview,
    _map_validation_reports_run_config,
    _sorted_media_registration_preview,
    _sorted_media_registration_run_config,
    load_definitions,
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
        assert statuses["map_unsorted_media_intake_schedule"] == "RUNNING"
        assert statuses["map_sorted_media_metadata_report_schedule"] == "RUNNING"
        assert cron_schedules["map_unsorted_media_intake_schedule"] == "0 4 * * *"
        assert cron_schedules["map_sorted_media_metadata_report_schedule"] == "0 3 * * *"


def test_sorted_registration_run_config_is_zero_config_ready() -> None:
    """Sorted-media registration should have cluster-safe Dagster defaults."""

    run_config = _sorted_media_registration_run_config()

    config = run_config["ops"]["map_register_sorted_media_scan"]["config"]
    assert config["s3_uri"] == "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/"
    assert config["max_sets"] == 0
    assert config["sample_limit"] == 25
    assert config["store_root"]


def test_full_pipeline_run_config_includes_all_cluster_assets() -> None:
    """The end-to-end Dagster job should be launchable without pasted YAML."""

    run_config = _map_ingestion_pipeline_run_config()

    assert set(run_config["ops"]) == {
        "map_register_sorted_media_scan",
        "map_sorted_media_metadata_report",
        "map_unsorted_media_intake",
    }
    assert run_config["ops"]["map_unsorted_media_intake"]["config"]["max_sets"] == 0


def test_validation_reports_job_is_zero_config_ready() -> None:
    """The Dagster validation job should be launchable directly from the UI."""

    run_config = _map_validation_reports_run_config()

    assert set(run_config["ops"]) == {
        "map_register_sorted_media_scan",
        "map_sorted_media_metadata_report",
        "map_unsorted_media_intake",
    }
    sorted_metadata = run_config["ops"]["map_sorted_media_metadata_report"]["config"]
    unsorted = run_config["ops"]["map_unsorted_media_intake"]["config"]
    registration = run_config["ops"]["map_register_sorted_media_scan"]["config"]
    assert sorted_metadata["output_path"].endswith("sorted-media-metadata-report-full.json")
    assert sorted_metadata["parse_sidecar_content"] is False
    assert unsorted["output_path"].endswith("unsorted-media-intake-full.json")
    assert unsorted["max_sets"] == 0
    assert registration["store_root"].endswith("sorted-validation-catalog")
    assert registration["max_sets"] == 0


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


def test_full_pipeline_preview_is_readable() -> None:
    """The final pipeline summary should expose the key counts."""

    preview = _map_ingestion_pipeline_preview({
        "unsorted_intake": {"summary": {"object_count": 10, "set_count": 4}},
        "sorted_metadata": {"summary": {"file_count": 12}},
        "sorted_registration": {"registered_count": 3, "review_needed_count": 1},
    })

    assert "Map ingestion pipeline" in preview
    assert "Unsorted objects: 10" in preview
    assert "Sorted files: 12" in preview
    assert "Registered datasets: 3" in preview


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
    assert "Sorted validation catalog" in preview
