"""Tests for the optional Dagster entrypoint in the map-ingestion package."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from map.ingestion.dagster_asset_payloads import (
    sorted_metadata_report_output,
    unsorted_intake_report_output,
)
from map.ingestion.dagster_config import SORTED_MEDIA_REGISTRATION_DEFAULTS
from map.ingestion.dagster_run_config import (
    map_cluster_smoke_run_config,
    map_validation_reports_run_config,
    sorted_media_metadata_run_config,
    unsorted_media_review_table_run_config,
    unsorted_review_intake_defaults,
)
from map.ingestion.dagster_defs import load_definitions
from map.ingestion.dagster_outputs import (
    json_report_output,
    review_table_output,
    sorted_registration_output,
)
from map.ingestion.dagster_previews import (
    map_validation_reports_preview,
    sorted_media_registration_preview,
)


def test_dagster_definitions_are_available_when_dagster_is_installed() -> None:
    """Keep Dagster optional for tests while validating the definitions entrypoint."""

    try:
        definitions = load_definitions()
    except RuntimeError as exc:
        assert "Dagster is not installed" in str(exc)
    else:
        assert definitions is not None
        assert definitions.get_job_def("standalone_validation_reports_job") is not None
        assert definitions.get_job_def("operator_review_table_job") is not None
        assert definitions.get_job_def("operator_review_actions_job") is not None
        assert (
            definitions.get_job_def("standalone_sorted_media_metadata_report_job") is not None
        )
        assert definitions.get_job_def("standalone_cluster_smoke_job") is not None
        assert definitions.get_job_def("map_ingestion_production_pipeline_job") is not None
        job_names = {job.name for job in definitions.get_repository_def().get_all_jobs()}
        assert "map_unsorted_media_intake_job" not in job_names
        assert "map_register_sorted_media_scan_job" not in job_names
        assert "map_ingestion_pipeline_job" not in job_names
        assert "map_ingestion_production_reports_job" not in job_names
        assert "map_validation_reports_job" not in job_names
        assert "map_unsorted_media_review_table_job" not in job_names
        assert "map_unsorted_media_review_actions_job" not in job_names
        assert "map_sorted_media_metadata_report_job" not in job_names
        assert "map_ingestion_cluster_smoke_job" not in job_names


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
            schedule.name: schedule.cron_schedule for schedule in repo.schedule_defs
        }
        assert statuses["operator_review_table_schedule"] == "RUNNING"
        assert statuses["standalone_sorted_media_metadata_schedule"] == "RUNNING"
        assert cron_schedules["operator_review_table_schedule"] == "0 4 * * *"
        assert cron_schedules["standalone_sorted_media_metadata_schedule"] == "0 3 * * *"


def test_dagster_assets_are_split_into_operator_groups() -> None:
    """The asset UI should not put every operator action in the default group."""

    try:
        definitions = load_definitions()
    except RuntimeError as exc:
        assert "Dagster is not installed" in str(exc)
    else:
        asset_graph = definitions.get_repository_def().asset_graph
        groups = {
            group: {key.to_user_string() for key in asset_graph.asset_keys_for_group(group)}
            for group in asset_graph.all_group_names
        }
        assert "default" not in groups
        assert "validation_reports" not in groups
        assert "cluster_smoke" not in groups
        assert groups["operator_guide"] == {"map_ingestion_00_start_here"}
        assert groups["operator_review"] == {
            "operator_review_actions",
            "operator_review_table",
            "operator_review_unsorted_intake",
        }
        assert groups["standalone_sorted_media"] == {
            "standalone_sorted_media_metadata_report",
            "standalone_sorted_media_registration",
        }
        assert groups["standalone_validation"] == {"standalone_validation_reports_summary"}
        assert groups["standalone_smoke"] == {"standalone_cluster_smoke_summary"}
        assert groups["production_pipeline"] == {
            "map_ingestion_01_unsorted_intake",
            "map_ingestion_02_spatial_classification",
            "map_ingestion_03_asset_organization",
            "map_ingestion_04_derivative_planning",
            "map_ingestion_05_storage_locations",
            "map_ingestion_06_stac_registration",
            "map_ingestion_07_publish_decision",
            "map_ingestion_08_pipeline_summary",
        }


def test_unsorted_review_table_run_config_is_zero_config_ready() -> None:
    """The review-table job should materialize report and table artifacts together."""

    run_config = unsorted_media_review_table_run_config()

    assert set(run_config["ops"]) == {
        "operator_review_table",
        "operator_review_unsorted_intake",
    }
    intake = run_config["ops"]["operator_review_unsorted_intake"]["config"]
    assert intake["max_sets"] == 0
    assert intake["max_sidecar_bytes"] == 4_000_000
    assert intake["parse_sidecar_content"] is True
    assert intake["parse_embedded_gps_content"] is True
    assert intake["max_embedded_gps_files_per_set"] == 1
    assert intake["max_embedded_gps_sets"] == 12
    assert intake["max_embedded_gps_media_bytes"] == 5_000_000_000
    assert intake["block_kml_dir"] == "/var/lib/map-ingestion/gis/IHV-current.kmz"
    assert intake["record_extractor_outputs"] is False
    assert intake["extractor_local_root"] == ""
    assert intake["max_extractor_output_bytes"] == 64_000
    assert intake["output_path"].endswith("unsorted-media-intake-full.json")
    review = run_config["ops"]["operator_review_table"]["config"]
    assert review["output_base_path"].endswith("unsorted-media-review-table")


def test_unsorted_review_asset_defaults_parse_gps_evidence() -> None:
    """Materializing the unsorted review asset directly should be review-useful."""

    defaults = unsorted_review_intake_defaults()

    assert defaults["max_sets"] == 0
    assert defaults["max_sidecar_bytes"] == 4_000_000
    assert defaults["parse_sidecar_content"] is True
    assert defaults["parse_embedded_gps_content"] is True
    assert defaults["max_embedded_gps_files_per_set"] == 1
    assert defaults["max_embedded_gps_sets"] == 12
    assert defaults["max_embedded_gps_media_bytes"] == 5_000_000_000
    assert defaults["block_kml_dir"] == "/var/lib/map-ingestion/gis/IHV-current.kmz"
    assert defaults["record_extractor_outputs"] is False
    assert defaults["extractor_local_root"] == ""
    assert defaults["max_extractor_output_bytes"] == 64_000


def test_sorted_metadata_run_config_keeps_extractor_outputs_opt_in() -> None:
    """The sorted metadata job should not execute full extractors by default."""

    run_config = sorted_media_metadata_run_config()
    config = run_config["ops"]["standalone_sorted_media_metadata_report"]["config"]

    assert config["record_extractor_outputs"] is False
    assert config["extractor_local_root"] == ""
    assert config["max_extractor_output_bytes"] == 64_000


def test_validation_reports_job_is_zero_config_ready() -> None:
    """The Dagster validation job should be launchable directly from the UI."""

    run_config = map_validation_reports_run_config()

    assert set(run_config["ops"]) == {
        "operator_review_table",
        "operator_review_unsorted_intake",
        "standalone_sorted_media_metadata_report",
        "standalone_sorted_media_registration",
    }
    sorted_metadata = run_config["ops"]["standalone_sorted_media_metadata_report"]["config"]
    unsorted = run_config["ops"]["operator_review_unsorted_intake"]["config"]
    registration = run_config["ops"]["standalone_sorted_media_registration"]["config"]
    review_table = run_config["ops"]["operator_review_table"]["config"]
    assert sorted_metadata["output_path"].endswith("sorted-media-metadata-report-full.json")
    assert sorted_metadata["parse_sidecar_content"] is False
    assert sorted_metadata["record_extractor_outputs"] is False
    assert sorted_metadata["extractor_local_root"] == ""
    assert unsorted["output_path"].endswith("unsorted-media-intake-full.json")
    assert unsorted["max_sets"] == 0
    assert unsorted["max_sidecar_bytes"] == 4_000_000
    assert unsorted["parse_embedded_gps_content"] is True
    assert unsorted["max_embedded_gps_files_per_set"] == 1
    assert unsorted["max_embedded_gps_sets"] == 12
    assert unsorted["max_embedded_gps_media_bytes"] == 5_000_000_000
    assert unsorted["record_extractor_outputs"] is False
    assert unsorted["extractor_local_root"] == ""
    assert registration["store_root"].endswith("sorted-validation-catalog")
    assert registration["max_sets"] == 0
    assert registration["store_kind"] == "local"
    assert review_table["output_base_path"].endswith("unsorted-media-review-table")


def test_cluster_smoke_job_is_bounded_and_non_destructive() -> None:
    """The cluster smoke job should exercise the pipeline without broad writes."""

    run_config = map_cluster_smoke_run_config()

    assert set(run_config["ops"]) == {
        "operator_review_table",
        "operator_review_unsorted_intake",
        "standalone_sorted_media_registration",
    }
    unsorted = run_config["ops"]["operator_review_unsorted_intake"]["config"]
    registration = run_config["ops"]["standalone_sorted_media_registration"]["config"]
    review_table = run_config["ops"]["operator_review_table"]["config"]
    assert unsorted["output_path"].endswith("cluster-smoke-unsorted-intake.json")
    assert unsorted["max_sets"] == 25
    assert unsorted["parse_sidecar_content"] is True
    assert unsorted["parse_embedded_gps_content"] is False
    assert unsorted["record_extractor_outputs"] is False
    assert unsorted["extractor_local_root"] == ""
    assert registration["store_root"].endswith("cluster-smoke-sorted-catalog")
    assert registration["max_sets"] == 1
    assert registration["store_kind"] == "local"
    assert review_table["output_base_path"].endswith("cluster-smoke-unsorted-review-table")


def test_asset_payload_report_helpers_write_json(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Moved Dagster payload helpers should preserve report option handling."""

    seen: dict[str, object] = {}

    def fake_sorted_report(options):
        seen["sorted_uri"] = options.uri
        seen["sorted_record_extractors"] = options.record_extractor_outputs
        return {"summary": {"file_count": 1}, "files": []}

    def fake_unsorted_report(options):
        seen["unsorted_max_sets"] = options.max_sets
        seen["unsorted_local_root"] = options.extractor_local_root
        return {"summary": {"set_count": 2}, "sets": []}

    monkeypatch.setattr(
        "map.ingestion.dagster_asset_payloads.build_sorted_media_metadata_report",
        fake_sorted_report,
    )
    monkeypatch.setattr(
        "map.ingestion.dagster_asset_payloads.build_unsorted_media_intake_report",
        fake_unsorted_report,
    )

    sorted_path, sorted_report = sorted_metadata_report_output(
        {
            "s3_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/",
            "output_path": str(tmp_path / "sorted.json"),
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
        "sorted_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/",
        "unsorted_local_root": "/mnt/ihv",
        "unsorted_max_sets": None,
    }
    assert json.loads(sorted_path.read_text(encoding="utf-8")) == sorted_report
    assert json.loads(unsorted_path.read_text(encoding="utf-8")) == unsorted_report


def test_dagster_k8s_manifest_mounts_gis_helpers_for_cluster_imports() -> None:
    """Cluster Dagster pods need the shared GIS helpers used by map ingestion."""

    manifest = Path("map/k8s/dagster.yaml").read_text(encoding="utf-8")

    assert "--from-file=GIS/scripts" in manifest
    assert "name: map-dagster-gis-scripts" in manifest
    assert manifest.count("mount_path: /workspace/GIS/scripts") == 1
    assert manifest.count("mountPath: /workspace/GIS/scripts") == 2


def test_dagster_webserver_does_not_mount_report_pvc() -> None:
    """The UI should not depend on report-storage PVC attach latency."""

    documents = [
        document
        for document in yaml.safe_load_all(Path("map/k8s/dagster.yaml").read_text())
        if document
    ]
    webserver = next(
        item
        for item in documents
        if item.get("kind") == "Deployment"
        and item["metadata"]["name"] == "map-dagster-webserver"
    )
    daemon = next(
        item
        for item in documents
        if item.get("kind") == "Deployment"
        and item["metadata"]["name"] == "map-dagster-daemon"
    )
    instance = next(
        item
        for item in documents
        if item.get("kind") == "ConfigMap"
        and item["metadata"]["name"] == "map-dagster-instance"
    )

    webserver_spec = webserver["spec"]["template"]["spec"]
    webserver_mounts = {
        mount["name"]: mount["mountPath"]
        for mount in webserver_spec["containers"][0]["volumeMounts"]
    }
    webserver_volumes = {volume["name"]: volume for volume in webserver_spec["volumes"]}
    daemon_mounts = {
        mount["name"]: mount["mountPath"]
        for mount in daemon["spec"]["template"]["spec"]["containers"][0]["volumeMounts"]
    }
    daemon_volumes = {
        volume["name"]: volume for volume in daemon["spec"]["template"]["spec"]["volumes"]
    }
    instance_config = yaml.safe_load(instance["data"]["dagster.yaml"])
    launcher_config = instance_config["run_launcher"]["config"]

    assert "dagster-data" not in webserver_mounts
    assert "dagster-data" not in webserver_volumes
    assert daemon_mounts["dagster-data"] == "/var/lib/map-ingestion"
    assert (
        daemon_volumes["dagster-data"]["persistentVolumeClaim"]["claimName"]
        == "map-dagster-data-v5"
    )
    assert launcher_config["volume_mounts"][0]["name"] == "dagster-data"
    assert launcher_config["volume_mounts"][0]["mount_path"] == "/var/lib/map-ingestion"
    assert (
        launcher_config["volumes"][0]["persistent_volume_claim"]["claim_name"]
        == "map-dagster-data-v5"
    )


def test_validation_reports_keep_local_catalog_when_live_registration_is_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Validation reports should not inherit live sorted-registration defaults."""

    monkeypatch.setitem(
        SORTED_MEDIA_REGISTRATION_DEFAULTS,
        "store_kind",
        "live",
    )

    run_config = map_validation_reports_run_config()
    registration = run_config["ops"]["standalone_sorted_media_registration"]["config"]

    assert registration["store_kind"] == "local"
    assert registration["store_root"].endswith("sorted-validation-catalog")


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
                "prefix": "IHV_UPLOAD/_sorted_data/BLOCKS",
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
    assert "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/" in preview
    assert "Catalog root:" in preview
    assert "Registered: 2" in preview
    assert "Review datasets" in preview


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
