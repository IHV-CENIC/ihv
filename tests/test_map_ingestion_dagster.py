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
from map.ingestion import dagster_report_writers
from map.ingestion.dagster_config import (
    DEFAULT_DAGSTER_S3_ARTIFACT_ROOT,
    SORTED_MEDIA_REGISTRATION_DEFAULTS,
)
from map.ingestion.dagster_run_config import (
    map_cluster_smoke_run_config,
    map_validation_reports_run_config,
    sorted_media_metadata_run_config,
    unsorted_media_review_table_run_config,
    unsorted_review_intake_defaults,
)
from map.ingestion.dagster_outputs import (
    json_report_output,
    review_table_output,
    sorted_registration_output,
)
from map.ingestion.dagster_previews import (
    map_validation_reports_preview,
    sorted_media_registration_preview,
)
from tests.map_ingestion_dagster_test_support import (
    dagster_op_names,
    dagster_op_config,
    load_optional_dagster_definitions,
)


def test_dagster_definitions_are_available_when_dagster_is_installed() -> None:
    """Keep Dagster optional for tests while validating the definitions entrypoint."""

    definitions = load_optional_dagster_definitions()
    if definitions is None:
        return

    assert definitions.get_job_def("standalone_validation_reports_job") is not None
    assert definitions.get_job_def("operator_review_table_job") is not None
    assert definitions.get_job_def("operator_review_actions_job") is not None
    assert definitions.get_job_def("operator_sorted_mismatch_corrections_job") is not None
    assert definitions.get_job_def("standalone_sorted_media_metadata_report_job") is not None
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

    definitions = load_optional_dagster_definitions()
    if definitions is None:
        return

    repo = definitions.get_repository_def()
    statuses = {
        schedule.name: getattr(schedule.default_status, "name", None)
        for schedule in repo.schedule_defs
    }
    cron_schedules = {schedule.name: schedule.cron_schedule for schedule in repo.schedule_defs}
    assert statuses["operator_review_table_schedule"] == "RUNNING"
    assert statuses["standalone_sorted_media_metadata_schedule"] == "RUNNING"
    assert cron_schedules["operator_review_table_schedule"] == "0 4 * * *"
    assert cron_schedules["standalone_sorted_media_metadata_schedule"] == "0 3 * * *"


def test_dagster_defaults_put_intermediate_artifacts_on_s3() -> None:
    """Write-heavy partial reports and caches should not default back to the PVC."""

    unsorted_run_config = unsorted_media_review_table_run_config()
    unsorted_extract = dagster_op_config(
        unsorted_run_config,
        "unsorted_intake_extract_set",
    )
    sorted_run_config = sorted_media_metadata_run_config()
    sorted_extract = dagster_op_config(sorted_run_config, "sorted_metadata_extract_set")

    assert unsorted_extract["embedded_gps_cache_root"].startswith(
        f"{DEFAULT_DAGSTER_S3_ARTIFACT_ROOT}/cache/"
    )
    assert unsorted_extract["set_report_cache_root"].startswith(
        f"{DEFAULT_DAGSTER_S3_ARTIFACT_ROOT}/cache/"
    )
    assert unsorted_extract["partial_output_root"].startswith(
        f"{DEFAULT_DAGSTER_S3_ARTIFACT_ROOT}/reports/"
    )
    assert sorted_extract["embedded_gps_cache_root"].startswith(
        f"{DEFAULT_DAGSTER_S3_ARTIFACT_ROOT}/cache/"
    )
    assert sorted_extract["set_report_cache_root"].startswith(
        f"{DEFAULT_DAGSTER_S3_ARTIFACT_ROOT}/cache/"
    )
    assert sorted_extract["partial_output_root"].startswith(
        f"{DEFAULT_DAGSTER_S3_ARTIFACT_ROOT}/reports/"
    )


def test_dagster_assets_are_split_into_operator_groups() -> None:
    """The asset UI should not put every operator action in the default group."""

    definitions = load_optional_dagster_definitions()
    if definitions is None:
        return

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

    assert dagster_op_names(run_config) == {
        "unsorted_intake_extract_set",
        "unsorted_intake_merge_sets",
        "unsorted_intake_set_paths",
    }
    execution_config = run_config["execution"]["config"]
    assert execution_config["max_concurrent"] == 12
    assert (
        execution_config["step_k8s_config"]["job_spec_config"]["backoff_limit"]
        == 2
    )
    intake = dagster_op_config(run_config, "unsorted_intake_extract_set")
    assert intake["max_sets"] == 0
    assert intake["max_sidecar_bytes"] == 4_000_000
    assert intake["parse_sidecar_content"] is True
    assert intake["parse_embedded_gps_content"] is True
    assert intake["max_embedded_gps_files_per_set"] == 0
    assert intake["max_embedded_gps_sets"] == 0
    assert intake["max_embedded_gps_media_bytes"] == 0
    assert intake["embedded_gps_sample_every"] == 1
    assert intake["skip_embedded_gps_when_sidecar_points"] is True
    assert intake["embedded_gps_cache_root"].endswith("/cache/embedded-gps")
    assert intake["set_report_cache_root"].endswith("/cache/unsorted-set-reports")
    assert intake["partial_output_root"].endswith("unsorted-media-intake-set-parts")
    assert intake["block_kml_dir"] == "/var/lib/map-ingestion/gis/IHV-current.kmz"
    assert intake["record_extractor_outputs"] is False
    assert intake["extractor_local_root"] == ""
    assert intake["max_extractor_output_bytes"] == 64_000
    assert intake["output_path"].endswith("unsorted-media-intake-full.json")
    review = dagster_op_config(run_config, "unsorted_intake_merge_sets")
    assert review["output_base_path"].endswith("unsorted-media-review-table")
    assert review["final_report_root"] == f"{DEFAULT_DAGSTER_S3_ARTIFACT_ROOT}/reports"


def test_unsorted_review_asset_defaults_parse_gps_evidence() -> None:
    """Materializing the unsorted review asset directly should be review-useful."""

    defaults = unsorted_review_intake_defaults()

    assert defaults["max_sets"] == 0
    assert defaults["max_sidecar_bytes"] == 4_000_000
    assert defaults["parse_sidecar_content"] is True
    assert defaults["parse_embedded_gps_content"] is True
    assert defaults["max_embedded_gps_files_per_set"] == 0
    assert defaults["max_embedded_gps_sets"] == 0
    assert defaults["max_embedded_gps_media_bytes"] == 0
    assert defaults["embedded_gps_sample_every"] == 1
    assert defaults["skip_embedded_gps_when_sidecar_points"] is True
    assert defaults["embedded_gps_cache_root"].endswith("/cache/embedded-gps")
    assert defaults["set_report_cache_root"].endswith("/cache/unsorted-set-reports")
    assert defaults["partial_output_root"].endswith("unsorted-media-intake-set-parts")
    assert defaults["block_kml_dir"] == "/var/lib/map-ingestion/gis/IHV-current.kmz"
    assert defaults["record_extractor_outputs"] is False
    assert defaults["extractor_local_root"] == ""
    assert defaults["max_extractor_output_bytes"] == 64_000


def test_sorted_metadata_run_config_parses_gps_evidence_without_extractors() -> None:
    """The sorted metadata job should verify GPS evidence without full extractors."""

    run_config = sorted_media_metadata_run_config()
    config = dagster_op_config(run_config, "sorted_metadata_extract_set")

    assert config["max_sidecar_bytes"] == 4_000_000
    assert config["parse_sidecar_content"] is True
    assert config["block_kml_dir"] == "/var/lib/map-ingestion/gis/IHV-current.kmz"
    assert config["parse_embedded_gps_content"] is True
    assert config["max_embedded_gps_files_per_set"] == 0
    assert config["max_embedded_gps_sets"] == 0
    assert config["max_embedded_gps_media_bytes"] == 5_000_000_000
    assert config["embedded_gps_sample_every"] == 1
    assert config["skip_embedded_gps_when_sidecar_points"] is True
    assert config["embedded_gps_cache_root"].endswith("/cache/embedded-gps")
    assert config["set_report_cache_root"].endswith("/cache/sorted-set-reports")
    assert config["partial_output_root"].endswith("sorted-media-metadata-set-parts")
    assert config["final_report_root"] == f"{DEFAULT_DAGSTER_S3_ARTIFACT_ROOT}/reports"
    assert config["record_extractor_outputs"] is False
    assert config["extractor_local_root"] == ""
    assert config["max_extractor_output_bytes"] == 64_000


def test_sorted_metadata_run_config_fans_out_set_extraction() -> None:
    """The sorted metadata job should run one extraction step per discovered set."""

    run_config = sorted_media_metadata_run_config()
    execution_config = run_config["execution"]["config"]

    assert execution_config["max_concurrent"] == 12
    assert (
        execution_config["step_k8s_config"]["job_spec_config"]["backoff_limit"]
        == 2
    )
    assert dagster_op_names(run_config) == {
        "sorted_metadata_extract_set",
        "sorted_metadata_merge_sets",
        "sorted_metadata_set_paths",
    }
    for op_name in dagster_op_names(run_config):
        config = dagster_op_config(run_config, op_name)
        assert config["parse_sidecar_content"] is True
        assert config["parse_embedded_gps_content"] is True
        assert config["max_embedded_gps_files_per_set"] == 0
        assert config["max_embedded_gps_sets"] == 0
        assert config["embedded_gps_sample_every"] == 1
        assert config["partial_output_root"].endswith("sorted-media-metadata-set-parts")
        assert config["final_report_root"].endswith("/reports")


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
        dagster_report_writers,
        "_run_aws",
        lambda command, **_kwargs: calls.append(command),
    )

    published = dagster_report_writers.publish_local_artifacts_to_s3(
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


def test_sorted_metadata_step_pods_can_recover_from_bad_nodes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sorted extraction steps should support pod recycling and node exclusions."""

    monkeypatch.setenv("MAP_SORTED_MEDIA_STEP_AVOID_NODES", "node-a.example,node-b.example,,")
    monkeypatch.setenv("MAP_SORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS", "2400")

    run_config = sorted_media_metadata_run_config()
    step_k8s_config = run_config["execution"]["config"]["step_k8s_config"]
    pod_spec_config = step_k8s_config["pod_spec_config"]
    node_affinity = pod_spec_config["affinity"]["node_affinity"]
    selector_terms = node_affinity[
        "required_during_scheduling_ignored_during_execution"
    ]["node_selector_terms"]
    match_expression = selector_terms[0]["match_expressions"][0]

    assert step_k8s_config["job_spec_config"]["backoff_limit"] == 2
    assert pod_spec_config["active_deadline_seconds"] == 2400
    assert match_expression == {
        "key": "kubernetes.io/hostname",
        "operator": "NotIn",
        "values": ["node-a.example", "node-b.example"],
    }


def test_validation_reports_job_is_zero_config_ready() -> None:
    """The Dagster validation job should be launchable directly from the UI."""

    run_config = map_validation_reports_run_config()

    assert dagster_op_names(run_config) == {
        "operator_review_table",
        "operator_review_unsorted_intake",
        "standalone_sorted_media_metadata_report",
        "standalone_sorted_media_registration",
    }
    sorted_metadata = dagster_op_config(run_config, "standalone_sorted_media_metadata_report")
    unsorted = dagster_op_config(run_config, "operator_review_unsorted_intake")
    registration = dagster_op_config(run_config, "standalone_sorted_media_registration")
    review_table = dagster_op_config(run_config, "operator_review_table")
    assert sorted_metadata["output_path"].endswith("sorted-media-metadata-report-full.json")
    assert sorted_metadata["parse_sidecar_content"] is True
    assert sorted_metadata["parse_embedded_gps_content"] is True
    assert sorted_metadata["block_kml_dir"] == "/var/lib/map-ingestion/gis/IHV-current.kmz"
    assert sorted_metadata["max_embedded_gps_files_per_set"] == 0
    assert sorted_metadata["max_embedded_gps_sets"] == 0
    assert sorted_metadata["embedded_gps_sample_every"] == 1
    assert sorted_metadata["skip_embedded_gps_when_sidecar_points"] is True
    assert sorted_metadata["embedded_gps_cache_root"].endswith("/cache/embedded-gps")
    assert sorted_metadata["set_report_cache_root"].endswith("/cache/sorted-set-reports")
    assert sorted_metadata["record_extractor_outputs"] is False
    assert sorted_metadata["extractor_local_root"] == ""
    assert unsorted["output_path"].endswith("unsorted-media-intake-full.json")
    assert unsorted["max_sets"] == 0
    assert unsorted["max_sidecar_bytes"] == 4_000_000
    assert unsorted["parse_embedded_gps_content"] is True
    assert unsorted["max_embedded_gps_files_per_set"] == 0
    assert unsorted["max_embedded_gps_sets"] == 0
    assert unsorted["max_embedded_gps_media_bytes"] == 0
    assert unsorted["embedded_gps_sample_every"] == 1
    assert unsorted["skip_embedded_gps_when_sidecar_points"] is True
    assert unsorted["embedded_gps_cache_root"].endswith("/cache/embedded-gps")
    assert unsorted["set_report_cache_root"].endswith("/cache/unsorted-set-reports")
    assert unsorted["record_extractor_outputs"] is False
    assert unsorted["extractor_local_root"] == ""
    assert registration["store_root"].endswith("sorted-validation-catalog")
    assert registration["max_sets"] == 0
    assert registration["store_kind"] == "local"
    assert review_table["output_base_path"].endswith("unsorted-media-review-table")


def test_cluster_smoke_job_is_bounded_and_non_destructive() -> None:
    """The cluster smoke job should exercise the pipeline without broad writes."""

    run_config = map_cluster_smoke_run_config()

    assert dagster_op_names(run_config) == {
        "operator_review_table",
        "operator_review_unsorted_intake",
        "standalone_sorted_media_registration",
    }
    unsorted = dagster_op_config(run_config, "operator_review_unsorted_intake")
    registration = dagster_op_config(run_config, "standalone_sorted_media_registration")
    review_table = dagster_op_config(run_config, "operator_review_table")
    assert unsorted["output_path"].endswith("cluster-smoke-unsorted-intake.json")
    assert unsorted["max_sets"] == 125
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
        seen["sorted_sample_every"] = options.embedded_gps_sample_every
        seen["sorted_skip_sidecar_embedded"] = (
            options.skip_embedded_gps_when_sidecar_points
        )
        seen["sorted_cache_root"] = options.embedded_gps_cache_root
        seen["sorted_set_cache_root"] = options.set_report_cache_root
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
    assert "--from-file=GIS/kmz" in manifest
    assert "name: map-dagster-gis-scripts" in manifest
    assert "name: map-dagster-gis-kmz" in manifest
    assert manifest.count("mount_path: /workspace/GIS/scripts") == 1
    assert manifest.count("mount_path: /workspace/GIS/kmz") == 1
    assert manifest.count("mountPath: /workspace/GIS/scripts") == 2
    assert manifest.count("mountPath: /workspace/GIS/kmz") == 2


def test_dagster_runtime_pods_share_local_artifact_storage() -> None:
    """Kubernetes step workers need shared Dagster artifacts for dynamic outputs."""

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

    assert webserver_mounts["dagster-data"] == "/var/lib/map-ingestion"
    assert (
        webserver_volumes["dagster-data"]["persistentVolumeClaim"]["claimName"]
        == "map-dagster-data-v5"
    )
    assert daemon_mounts["dagster-data"] == "/var/lib/map-ingestion"
    assert (
        daemon_volumes["dagster-data"]["persistentVolumeClaim"]["claimName"]
        == "map-dagster-data-v5"
    )
    assert (
        instance_config["local_artifact_storage"]["config"]["base_dir"]
        == "/var/lib/map-ingestion/dagster-storage"
    )
    assert launcher_config["volume_mounts"][0]["name"] == "dagster-data"
    assert launcher_config["volume_mounts"][0]["mount_path"] == "/var/lib/map-ingestion"
    assert (
        launcher_config["volumes"][0]["persistent_volume_claim"]["claim_name"]
        == "map-dagster-data-v5"
    )


def test_dagster_runtime_image_includes_ps_and_sorted_set_pod_cap() -> None:
    """The live Dagster image should support process inspection and capped set fan-out."""

    manifest = Path("map/k8s/dagster.yaml").read_text(encoding="utf-8")
    dockerfile = Path("map/k8s/Dockerfile.dagster").read_text(encoding="utf-8")
    documents = [document for document in yaml.safe_load_all(manifest) if document]
    instance = next(
        item
        for item in documents
        if item.get("kind") == "ConfigMap"
        and item["metadata"]["name"] == "map-dagster-instance"
    )
    instance_config = yaml.safe_load(instance["data"]["dagster.yaml"])
    launcher_config = instance_config["run_launcher"]["config"]

    assert "procps" in dockerfile
    assert "boto3>=1.34.0" in dockerfile
    assert "import boto3" in dockerfile
    assert "ps -o pid= -p 1" in dockerfile
    assert manifest.count("command -v ps >/dev/null") == 2
    assert manifest.count("20260624-boto3-review-actions") == 3
    assert manifest.count("MAP_REVIEW_ACTION_COPY_WORKERS") == 3
    assert manifest.count("MAP_REVIEW_ACTION_S3_RUNTIME") == 3
    assert manifest.count("import boto3") == 2
    assert manifest.count("MAP_SORTED_MEDIA_STEP_AVOID_NODES") == 3
    assert manifest.count("MAP_SORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS") == 3
    assert "MAP_REVIEW_ACTION_COPY_WORKERS=32" in launcher_config["env_vars"]
    assert "MAP_REVIEW_ACTION_S3_RUNTIME=boto3" in launcher_config["env_vars"]
    assert "MAP_SORTED_MEDIA_SET_POD_CONCURRENCY=12" in launcher_config["env_vars"]
    assert "MAP_SORTED_MEDIA_STEP_BACKOFF_LIMIT=2" in launcher_config["env_vars"]
    assert (
        "MAP_SORTED_MEDIA_STEP_AVOID_NODES="
        "k8s-a100-01.suncorridor.org,pas.loui.net.internet2.edu,msu-nrp.aglt2.org"
        in launcher_config["env_vars"]
    )
    assert (
        "MAP_SORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS=3600"
        in launcher_config["env_vars"]
    )


def test_dagster_step_executor_has_required_rbac() -> None:
    """The Kubernetes step executor needs status reads and cleanup permissions."""

    documents = [
        document
        for document in yaml.safe_load_all(Path("map/k8s/dagster.yaml").read_text())
        if document
    ]
    role = next(
        item
        for item in documents
        if item.get("kind") == "Role"
        and item["metadata"]["name"] == "map-dagster-run-launcher"
    )
    rules = role["rules"]

    assert any(
        rule.get("apiGroups") == ["batch"]
        and rule.get("resources") == ["jobs/status"]
        and {"get", "list", "watch"}.issubset(set(rule.get("verbs") or []))
        for rule in rules
    )
    assert any(
        rule.get("apiGroups") == [""]
        and rule.get("resources") == ["pods"]
        and {"delete", "get", "list", "watch"}.issubset(set(rule.get("verbs") or []))
        for rule in rules
    )
    assert any(
        rule.get("apiGroups") == [""]
        and rule.get("resources") == ["pods/log", "events"]
        and {"get", "list", "watch"}.issubset(set(rule.get("verbs") or []))
        for rule in rules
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
    registration = dagster_op_config(run_config, "standalone_sorted_media_registration")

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
