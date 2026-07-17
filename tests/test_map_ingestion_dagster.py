"""Tests for the optional Dagster entrypoint in the map-ingestion package."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from map.ingestion import (
    dagster_asset_payloads,
    dagster_previews,
)
from map.ingestion.dagster_asset_payloads import (
    sorted_metadata_report_output,
    unsorted_intake_report_output,
)
from map.ingestion import dagster_report_writers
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
    load_optional_dagster_definitions,
)


def test_dagster_asset_payloads_exposes_only_payload_operations() -> None:
    """The asset payload owner should not re-export report or writer helpers."""

    for name in (
        "DEFAULT_SORTED_PREFIX",
        "MetadataReportOptions",
        "UnsortedIntakeOptions",
        "build_sorted_media_metadata_report",
        "build_unsorted_media_intake_report",
        "positive_int_or_none",
        "write_configured_report",
    ):
        assert name not in dagster_asset_payloads.__dict__
    assert set(dagster_asset_payloads.__all__) == {
        "sorted_metadata_options",
        "sorted_metadata_report_output",
        "unsorted_intake_options",
        "unsorted_intake_report_output",
    }


def test_dagster_previews_exposes_only_preview_operations() -> None:
    """The preview owner should not re-export report and candidate helpers."""

    for name in (
        "report_source",
        "sorting_candidate",
        "sorting_candidate_reasons",
        "sorting_candidate_status",
        "store_root_default",
    ):
        assert name not in dagster_previews.__dict__
    assert set(dagster_previews.__all__) == {
        "human_readable_bytes",
        "map_validation_reports_preview",
        "sorted_media_metadata_preview",
        "sorted_media_registration_preview",
        "source_uri",
        "unsorted_media_intake_preview",
    }


def test_dagster_outputs_exposes_only_file_backed_output_operations() -> None:
    """The file-backed output owner should not publish implementation imports."""

    from map.ingestion import dagster_outputs

    for name in ("json", "Path", "Any"):
        assert name not in dagster_outputs.__dict__
    assert set(dagster_outputs.__all__) == {
        "json_report_output",
        "review_table_output",
        "sorted_registration_output",
    }


def test_standalone_asset_aggregate_keeps_implementation_modules_private() -> None:
    """The standalone aggregate should expose asset wiring, not implementation modules."""

    pytest.importorskip("dagster")
    from map.ingestion import dagster_standalone_assets

    for name in (
        "dagster_operator_review_assets",
        "dagster_standalone_smoke_assets",
        "dagster_standalone_sorted_assets",
        "dagster_standalone_validation_assets",
    ):
        assert name not in dagster_standalone_assets.__dict__
    assert set(dagster_standalone_assets.__all__) == {
        "STANDALONE_DAGSTER_ASSET_SET",
        "STANDALONE_DAGSTER_ASSETS",
        "StandaloneDagsterAssetSet",
    }


def test_standalone_asset_modules_expose_only_asset_declarations() -> None:
    """Standalone asset modules should not re-export their imported implementation helpers."""

    pytest.importorskip("dagster")
    from map.ingestion import (
        dagster_operator_review_assets,
        dagster_standalone_smoke_assets,
        dagster_standalone_sorted_assets,
        dagster_standalone_validation_assets,
    )

    module_exports = {
        dagster_operator_review_assets: {
            "operator_review_table",
            "operator_review_unsorted_intake",
        },
        dagster_standalone_sorted_assets: {
            "standalone_sorted_media_metadata_report",
            "standalone_sorted_media_registration",
        },
        dagster_standalone_smoke_assets: {"standalone_cluster_smoke_summary"},
        dagster_standalone_validation_assets: {"standalone_validation_reports_summary"},
    }
    private_names = {
        "unsorted_intake_report_output",
        "UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA",
        "UNSORTED_REVIEW_INTAKE_DEFAULTS",
        "UNSORTED_REVIEW_TABLE_CONFIG_SCHEMA",
        "unsorted_media_intake_preview",
        "unsorted_review_table_artifacts",
        "standalone_report_output",
        "sorted_metadata_report_output",
        "SORTED_MEDIA_METADATA_REPORT_DEFAULTS",
        "SORTED_MEDIA_REGISTRATION_DEFAULTS",
        "store_root_default",
        "SORTED_MEDIA_METADATA_CONFIG_SCHEMA",
        "SORTED_MEDIA_REGISTRATION_CONFIG_SCHEMA",
        "sorted_media_metadata_preview",
        "sorted_media_registration_preview",
        "sorted_registration_summary",
        "cluster_smoke_result",
        "cluster_smoke_preview",
        "MAP_CLUSTER_SMOKE_DEFAULTS",
        "operator_review_table",
        "operator_review_unsorted_intake",
        "standalone_sorted_media_registration",
        "MAP_VALIDATION_REPORTS_DEFAULTS",
        "json_report_output",
        "map_validation_reports_preview",
        "review_table_output",
        "sorted_registration_output",
        "standalone_sorted_media_metadata_report",
        "validation_reports_metadata_summary",
        "validation_reports_summary",
    }
    for module, expected_exports in module_exports.items():
        assert set(module.__all__) == expected_exports
        assert private_names.difference(expected_exports).isdisjoint(module.__dict__)


def test_dagster_jobs_exposes_only_job_definition_operations() -> None:
    """The job aggregate should not re-export imported configs or prebuilt jobs."""

    pytest.importorskip("dagster")
    from map.ingestion import dagster_jobs

    for name in (
        "map_cluster_smoke_run_config",
        "map_production_ingestion_run_config",
        "map_validation_reports_run_config",
        "sorted_media_metadata_run_config",
        "unsorted_media_review_table_run_config",
        "standalone_sorted_media_metadata_report_job",
        "operator_review_table_job",
    ):
        assert name not in dagster_jobs.__dict__
    assert set(dagster_jobs.__all__) == {
        "DagsterJobDefinitions",
        "build_dagster_job_definitions",
    }


def test_dagster_definitions_exposes_only_entrypoint_operations() -> None:
    """The optional definitions entrypoint should not re-export assembly dependencies."""

    from map.ingestion import dagster_defs

    for name in (
        "Definitions",
        "asset",
        "operator_review_actions",
        "operator_sorted_mismatch_corrections",
        "build_dagster_job_definitions",
        "PRODUCTION_PIPELINE_ASSETS",
        "STANDALONE_DAGSTER_ASSET_SET",
        "STANDALONE_DAGSTER_ASSETS",
        "dagster_jobs",
    ):
        assert name not in dagster_defs.__dict__
    assert set(dagster_defs.__all__) == {"defs", "load_definitions"}


def test_dagster_review_actions_exposes_only_the_asset_operation() -> None:
    """The review-action adapter should not re-export workflow implementation helpers."""

    from map.ingestion import dagster_review_actions

    for name in (
        "os",
        "MetadataValue",
        "Output",
        "asset",
        "publish_local_artifacts_to_s3",
        "write_review_action_workflow",
        "dagster_artifact_root_default",
        "OPERATOR_REVIEW_ACTIONS_CONFIG_SCHEMA",
        "review_action_workflow_request_from_config",
    ):
        assert name not in dagster_review_actions.__dict__
    assert dagster_review_actions.__all__ == ["operator_review_actions"]


def test_parallel_dagster_jobs_expose_only_job_and_op_operations() -> None:
    """Parallel job adapters should not re-export their implementation helpers."""

    pytest.importorskip("dagster")
    from map.ingestion import (
        dagster_sorted_metadata_parallel,
        dagster_unsorted_intake_parallel,
    )

    module_private_names = {
        dagster_unsorted_intake_parallel: {
            "unsorted_intake_options",
            "UNSORTED_REVIEW_TABLE_PARALLEL_CONFIG_SCHEMA",
            "UNSORTED_REVIEW_TABLE_PARALLEL_DEFAULTS",
            "unsorted_media_intake_preview",
            "partial_report_artifact_path",
            "publish_local_artifacts_to_s3",
            "read_json_reports",
            "set_mapping_key",
            "write_configured_report",
            "write_json_report",
            "unsorted_review_table_artifacts",
            "unsorted_media_review_table_run_config",
            "build_unsorted_media_intake_report_for_set",
            "discover_unsorted_media_intake_sets",
            "merge_unsorted_media_intake_reports",
            "k8s_job_executor",
        },
        dagster_sorted_metadata_parallel: {
            "sorted_metadata_options",
            "SORTED_MEDIA_METADATA_REPORT_DEFAULTS",
            "SORTED_MEDIA_METADATA_CONFIG_SCHEMA",
            "sorted_media_metadata_preview",
            "partial_report_artifact_path",
            "publish_local_artifacts_to_s3",
            "read_json_reports",
            "set_mapping_key",
            "write_configured_report",
            "write_json_report",
            "sorted_media_metadata_run_config",
            "build_sorted_media_metadata_report_for_set",
            "discover_sorted_media_metadata_sets",
            "merge_sorted_media_metadata_reports",
            "write_sorted_media_tag_mismatch_reports",
            "k8s_job_executor",
        },
    }
    for module, private_names in module_private_names.items():
        assert private_names.isdisjoint(module.__dict__)

    assert set(dagster_unsorted_intake_parallel.__all__) == {
        "operator_review_table_job",
        "unsorted_intake_extract_set",
        "unsorted_intake_merge_sets",
        "unsorted_intake_set_paths",
    }
    assert set(dagster_sorted_metadata_parallel.__all__) == {
        "standalone_sorted_media_metadata_report_job",
        "sorted_metadata_extract_set",
        "sorted_metadata_merge_sets",
        "sorted_metadata_set_paths",
    }


def test_dagster_configuration_modules_expose_only_configuration_operations() -> None:
    """Dagster config modules should not re-export source defaults or request types."""

    pytest.importorskip("dagster")
    from map.ingestion import dagster_operator_schemas, dagster_review_action_config

    for name in (
        "Bool",
        "Int",
        "String",
        "SORTED_MEDIA_METADATA_REPORT_DEFAULTS",
        "SORTED_MEDIA_REGISTRATION_DEFAULTS",
        "UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS",
        "unsorted_review_intake_defaults",
        "config_schema_from_defaults",
    ):
        assert name not in dagster_operator_schemas.__dict__
    assert set(dagster_operator_schemas.__all__) == {
        "SORTED_MEDIA_METADATA_CONFIG_SCHEMA",
        "SORTED_MEDIA_REGISTRATION_CONFIG_SCHEMA",
        "UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA",
        "UNSORTED_REVIEW_INTAKE_DEFAULTS",
        "UNSORTED_REVIEW_TABLE_CONFIG_SCHEMA",
        "UNSORTED_REVIEW_TABLE_PARALLEL_CONFIG_SCHEMA",
        "UNSORTED_REVIEW_TABLE_PARALLEL_DEFAULTS",
    }

    for name in ("Bool", "Field", "Int", "String", "Mapping", "Any"):
        assert name not in dagster_review_action_config.__dict__
    assert "ReviewActionWorkflowRequest" not in dagster_review_action_config.__dict__
    assert set(dagster_review_action_config.__all__) == {
        "OPERATOR_REVIEW_ACTIONS_CONFIG_SCHEMA",
        "review_action_workflow_request_from_config",
    }

    from map.ingestion import dagster_step_config

    assert "os" not in dagster_step_config.__dict__
    assert "int_env" not in dagster_step_config.__dict__
    assert dagster_step_config.__all__ == [
        "MediaStepPodSettings",
        "sorted_media_metadata_step_pod_settings",
        "unsorted_media_intake_step_pod_settings",
    ]
    for retired_accessor in (
        "sorted_media_metadata_set_pod_concurrency",
        "sorted_media_metadata_step_active_deadline_seconds",
        "sorted_media_metadata_step_avoid_nodes",
        "sorted_media_metadata_step_backoff_limit",
        "unsorted_media_intake_set_pod_concurrency",
        "unsorted_media_intake_step_active_deadline_seconds",
        "unsorted_media_intake_step_avoid_nodes",
        "unsorted_media_intake_step_backoff_limit",
    ):
        assert retired_accessor not in dagster_step_config.__dict__


def test_standalone_output_adapters_expose_only_their_declared_operations() -> None:
    """Standalone output adapters should not re-export their canonical helper functions."""

    pytest.importorskip("dagster")
    from map.ingestion import dagster_review_table_payloads, dagster_standalone_outputs

    assert "report_stage_output" not in dagster_standalone_outputs.__dict__
    assert dagster_standalone_outputs.__all__ == ["standalone_report_output"]

    assert (
        "write_unsorted_review_table_artifacts" not in dagster_review_table_payloads.__dict__
    )
    assert dagster_review_table_payloads.__all__ == ["unsorted_review_table_artifacts"]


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
    assert definitions.get_job_def("map_sorted_odm_pipeline_job") is not None
    assert definitions.get_job_def("map_sorted_extractor_job") is not None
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
    assert manifest.count("20260625-exiftool-1359-cache-bump") == 3
    assert manifest.count("MAP_REVIEW_ACTION_COPY_WORKERS") == 3
    assert manifest.count("MAP_REVIEW_ACTION_S3_RUNTIME") == 3
    assert manifest.count("MAP_SORTED_EXTRACTOR_RESOURCE_PROFILE") == 3
    assert manifest.count("import boto3") == 2
    assert manifest.count("MAP_SORTED_MEDIA_STEP_AVOID_NODES") == 3
    assert manifest.count("MAP_SORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS") == 3
    assert "MAP_REVIEW_ACTION_COPY_WORKERS=4" in launcher_config["env_vars"]
    assert "MAP_REVIEW_ACTION_S3_RUNTIME=boto3" in launcher_config["env_vars"]
    assert "MAP_SORTED_EXTRACTOR_RESOURCE_PROFILE=throughput" in launcher_config["env_vars"]
    assert "MAP_SORTED_MEDIA_SET_POD_CONCURRENCY=12" in launcher_config["env_vars"]
    assert "MAP_SORTED_MEDIA_STEP_BACKOFF_LIMIT=2" in launcher_config["env_vars"]
    assert (
        "MAP_SORTED_MEDIA_STEP_AVOID_NODES="
        "k8s-a100-01.suncorridor.org,pas.loui.net.internet2.edu,msu-nrp.aglt2.org,"
        "nautilus-it-gpu05.fullerton.edu,nautilus-it-gpu06.fullerton.edu,"
        "hpc-nrp-g1.nmsu.edu" in launcher_config["env_vars"]
    )
    assert (
        "MAP_SORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS=14400"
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
