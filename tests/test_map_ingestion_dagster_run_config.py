"""Tests for Dagster map-ingestion run configuration defaults."""

from __future__ import annotations

from pathlib import Path

import pytest

from map.ingestion import (
    dagster_config,
    dagster_direct_odm_batch_run_config,
    dagster_operational_config,
    dagster_review_actions,
    dagster_run_config,
    dagster_run_config_helpers,
    dagster_sorted_extractor_run_config,
    dagster_sorted_odm_run_config,
)
from map.ingestion.dagster_config import (
    DEFAULT_DAGSTER_S3_ARTIFACT_ROOT,
    SORTED_MEDIA_REGISTRATION_DEFAULTS,
)
from map.ingestion.dagster_production_config import map_production_ingestion_defaults
from map.ingestion.dagster_run_config import (
    map_cluster_smoke_run_config,
    map_validation_reports_run_config,
    sorted_media_metadata_run_config,
    unsorted_media_review_table_run_config,
    unsorted_review_intake_defaults,
)
from map.ingestion.dagster_step_config import unsorted_media_intake_step_pod_settings
from tests.map_ingestion_dagster_test_support import (
    dagster_op_config,
    dagster_op_names,
)


def test_dagster_run_config_modules_expose_only_declared_operations() -> None:
    """Run-config modules should not publish their imported implementation helpers."""

    module_exports = {
        dagster_config: {
            "DEFAULT_CLUSTER_BOUNDARY_SOURCE",
            "DEFAULT_DAGSTER_S3_ARTIFACT_ROOT",
            "DEFAULT_UNSORTED_REVIEW_MAX_EMBEDDED_GPS_MEDIA_BYTES",
            "DEFAULT_UNSORTED_REVIEW_MAX_SIDECAR_BYTES",
            "SORTED_MEDIA_METADATA_REPORT_DEFAULTS",
            "SORTED_MEDIA_REGISTRATION_DEFAULTS",
            "UNSORTED_MEDIA_INTAKE_DEFAULTS",
            "dagster_artifact_root_default",
            "sorted_media_metadata_defaults",
            "sorted_media_registration_defaults",
            "unsorted_media_intake_defaults",
        },
        dagster_operational_config: {
            "MAP_CLUSTER_SMOKE_DEFAULTS",
            "MAP_VALIDATION_REPORTS_DEFAULTS",
            "UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS",
            "map_cluster_smoke_defaults",
            "map_validation_reports_defaults",
            "unsorted_media_review_table_defaults",
        },
        dagster_run_config_helpers: {
            "local_sorted_registration_config",
            "ops_run_config",
            "review_unsorted_intake_config",
        },
        dagster_run_config: {
            "map_cluster_smoke_run_config",
            "map_validation_reports_run_config",
            "sorted_media_metadata_run_config",
            "unsorted_media_review_table_run_config",
            "unsorted_review_intake_defaults",
        },
        dagster_direct_odm_batch_run_config: {"map_direct_odm_batch_run_config"},
        dagster_sorted_extractor_run_config: {"map_sorted_extractor_run_config"},
        dagster_sorted_odm_run_config: {"map_sorted_odm_pipeline_run_config"},
    }
    private_names = {
        "Any",
        "Mapping",
        "DEFAULT_CLUSTER_BOUNDARY_SOURCE",
        "DEFAULT_SORTED_MEDIA_URI",
        "DEFAULT_SORTED_PREFIX",
        "DEFAULT_UNSORTED_MEDIA_URI",
        "DEFAULT_UNSORTED_REVIEW_MAX_SIDECAR_BYTES",
        "MAP_CLUSTER_SMOKE_DEFAULTS",
        "MAP_VALIDATION_REPORTS_DEFAULTS",
        "SORTED_MEDIA_METADATA_REPORT_DEFAULTS",
        "SORTED_MEDIA_REGISTRATION_DEFAULTS",
        "UNSORTED_MEDIA_INTAKE_DEFAULTS",
        "UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS",
        "bool_env",
        "dagster_artifact_root_default",
        "int_env",
        "local_sorted_registration_config",
        "ops_run_config",
        "review_unsorted_intake_config",
        "store_root_default",
    }

    for module, exports in module_exports.items():
        assert set(module.__all__) == exports
        assert not (private_names - exports).intersection(module.__dict__)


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
    assert sorted_extract["exclude_derivative_outputs"] is True


def test_sorted_metadata_defaults_exclude_generated_derivative_subtrees(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The capture-sorting review must not fan out generated ODM/OpenSfM children."""

    monkeypatch.delenv("MAP_SORTED_MEDIA_INCLUDE_DERIVATIVE_OUTPUTS", raising=False)
    assert (
        dagster_config.sorted_media_metadata_defaults()["exclude_derivative_outputs"] is True
    )

    monkeypatch.setenv("MAP_SORTED_MEDIA_INCLUDE_DERIVATIVE_OUTPUTS", "true")
    assert (
        dagster_config.sorted_media_metadata_defaults()["exclude_derivative_outputs"] is False
    )


def test_dagster_boundary_source_overrides_are_scope_specific(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A retired generic boundary setting cannot affect unrelated Dagster jobs."""

    scoped_names = (
        "MAP_UNSORTED_BLOCK_KML_DIR",
        "MAP_SORTED_MEDIA_BLOCK_KML_DIR",
        "MAP_VALIDATION_UNSORTED_BLOCK_KML_DIR",
        "MAP_PRODUCTION_BLOCK_KML_DIR",
    )
    for name in scoped_names:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MAP_BLOCK_KML_DIR", "/tmp/legacy-boundaries.kmz")

    assert dagster_config.unsorted_media_intake_defaults()["block_kml_dir"] == (
        "/var/lib/map-ingestion/gis/IHV-current.kmz"
    )
    assert dagster_config.sorted_media_metadata_defaults()["block_kml_dir"] == (
        "/var/lib/map-ingestion/gis/IHV-current.kmz"
    )
    assert (
        dagster_run_config_helpers.review_unsorted_intake_config(
            output_path="/tmp/review.json",
            max_sets=0,
            parse_embedded_gps_content=True,
        )["block_kml_dir"]
        == "/var/lib/map-ingestion/gis/IHV-current.kmz"
    )
    assert map_production_ingestion_defaults()["block_kml_dir"] == (
        "/var/lib/map-ingestion/gis/IHV-current.kmz"
    )

    expected_sources = {
        "MAP_UNSORTED_BLOCK_KML_DIR": "/tmp/unsorted-boundaries.kmz",
        "MAP_SORTED_MEDIA_BLOCK_KML_DIR": "/tmp/sorted-boundaries.kmz",
        "MAP_VALIDATION_UNSORTED_BLOCK_KML_DIR": "/tmp/validation-boundaries.kmz",
        "MAP_PRODUCTION_BLOCK_KML_DIR": "/tmp/production-boundaries.kmz",
    }
    for name, source in expected_sources.items():
        monkeypatch.setenv(name, source)

    assert (
        dagster_config.unsorted_media_intake_defaults()["block_kml_dir"]
        == (expected_sources["MAP_UNSORTED_BLOCK_KML_DIR"])
    )
    assert (
        dagster_config.sorted_media_metadata_defaults()["block_kml_dir"]
        == (expected_sources["MAP_SORTED_MEDIA_BLOCK_KML_DIR"])
    )
    assert (
        dagster_run_config_helpers.review_unsorted_intake_config(
            output_path="/tmp/review.json",
            max_sets=0,
            parse_embedded_gps_content=True,
        )["block_kml_dir"]
        == expected_sources["MAP_VALIDATION_UNSORTED_BLOCK_KML_DIR"]
    )
    assert (
        map_production_ingestion_defaults()["block_kml_dir"]
        == expected_sources["MAP_PRODUCTION_BLOCK_KML_DIR"]
    )


def test_dagster_artifact_and_report_overrides_are_scope_specific(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep retired shared artifact aliases out of independent Dagster jobs."""

    artifact_root = "s3://canonical/artifacts"
    monkeypatch.setenv("MAP_DAGSTER_ARTIFACT_ROOT", artifact_root)
    monkeypatch.setenv("MAP_DAGSTER_S3_ARTIFACT_ROOT", "s3://retired/artifacts")
    monkeypatch.setenv(
        "MAP_UNSORTED_EMBEDDED_GPS_CACHE_ROOT",
        "s3://canonical/unsorted-cache",
    )
    monkeypatch.setenv(
        "MAP_SORTED_MEDIA_EMBEDDED_GPS_CACHE_ROOT",
        "s3://retired/sorted-cache",
    )
    monkeypatch.setenv(
        "MAP_UNSORTED_FINAL_REPORT_ROOT",
        "s3://canonical/unsorted-reports",
    )
    monkeypatch.setenv(
        "MAP_SORTED_MEDIA_FINAL_REPORT_ROOT",
        "s3://canonical/sorted-reports",
    )
    monkeypatch.setenv("MAP_DAGSTER_FINAL_REPORT_ROOT", "s3://retired/reports")

    assert dagster_config.dagster_artifact_root_default() == artifact_root
    assert (
        dagster_config.unsorted_media_intake_defaults()["embedded_gps_cache_root"]
        == "s3://canonical/unsorted-cache"
    )
    assert (
        dagster_config.sorted_media_metadata_defaults()["final_report_root"]
        == "s3://canonical/sorted-reports"
    )
    assert (
        dagster_operational_config.unsorted_media_review_table_defaults()["final_report_root"]
        == "s3://canonical/unsorted-reports"
    )

    owners = (
        dagster_config,
        dagster_operational_config,
        dagster_review_actions,
    )
    owner_source = "\n".join(
        Path(module.__file__).read_text(encoding="utf-8") for module in owners
    )
    assert "MAP_DAGSTER_S3_ARTIFACT_ROOT" not in owner_source
    assert "MAP_DAGSTER_FINAL_REPORT_ROOT" not in owner_source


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
    assert execution_config["step_k8s_config"]["job_spec_config"]["backoff_limit"] == 2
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
    assert execution_config["step_k8s_config"]["job_spec_config"]["backoff_limit"] == 2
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
    selector_terms = node_affinity["required_during_scheduling_ignored_during_execution"][
        "node_selector_terms"
    ]
    match_expression = selector_terms[0]["match_expressions"][0]

    assert step_k8s_config["job_spec_config"]["backoff_limit"] == 2
    assert pod_spec_config["active_deadline_seconds"] == 2400
    assert match_expression == {
        "key": "kubernetes.io/hostname",
        "operator": "NotIn",
        "values": ["node-a.example", "node-b.example"],
    }


def test_unsorted_step_pods_use_only_unsorted_runtime_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unsorted extraction should not inherit the sorted environment family."""

    monkeypatch.setenv("MAP_SORTED_MEDIA_STEP_AVOID_NODES", "sorted-node.example")
    monkeypatch.setenv("MAP_SORTED_MEDIA_SET_POD_CONCURRENCY", "3")
    monkeypatch.setenv("MAP_SORTED_MEDIA_STEP_BACKOFF_LIMIT", "1")
    monkeypatch.setenv("MAP_SORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS", "300")
    monkeypatch.delenv("MAP_UNSORTED_MEDIA_STEP_AVOID_NODES", raising=False)
    monkeypatch.delenv("MAP_UNSORTED_MEDIA_SET_POD_CONCURRENCY", raising=False)
    monkeypatch.delenv("MAP_UNSORTED_MEDIA_STEP_BACKOFF_LIMIT", raising=False)
    monkeypatch.delenv("MAP_UNSORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS", raising=False)

    assert unsorted_media_intake_step_pod_settings().max_concurrent == 12
    assert unsorted_media_intake_step_pod_settings().backoff_limit == 2
    assert unsorted_media_intake_step_pod_settings().active_deadline_seconds == 0
    assert unsorted_media_intake_step_pod_settings().avoid_nodes == ()

    unsorted_avoid_nodes = "node-a.example,node-b.example,,"
    monkeypatch.setenv("MAP_UNSORTED_MEDIA_STEP_AVOID_NODES", unsorted_avoid_nodes)
    monkeypatch.setenv("MAP_UNSORTED_MEDIA_SET_POD_CONCURRENCY", "7")
    monkeypatch.setenv("MAP_UNSORTED_MEDIA_STEP_BACKOFF_LIMIT", "4")
    monkeypatch.setenv("MAP_UNSORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS", "2400")

    settings = unsorted_media_intake_step_pod_settings()
    run_config = unsorted_media_review_table_run_config()
    execution_config = run_config["execution"]["config"]
    step_k8s_config = execution_config["step_k8s_config"]
    pod_spec_config = step_k8s_config["pod_spec_config"]
    match_expression = pod_spec_config["affinity"]["node_affinity"][
        "required_during_scheduling_ignored_during_execution"
    ]["node_selector_terms"][0]["match_expressions"][0]

    assert settings.max_concurrent == 7
    assert settings.backoff_limit == 4
    assert settings.active_deadline_seconds == 2400
    assert settings.avoid_nodes == (
        "node-a.example",
        "node-b.example",
    )
    assert execution_config["max_concurrent"] == 7
    assert step_k8s_config["job_spec_config"]["backoff_limit"] == 4
    assert pod_spec_config["active_deadline_seconds"] == 2400
    assert match_expression == {
        "key": "kubernetes.io/hostname",
        "operator": "NotIn",
        "values": ["node-a.example", "node-b.example"],
    }


def test_unsorted_step_avoid_nodes_can_be_configured_or_cleared(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Operators can configure or clear unsorted node exclusions directly."""

    monkeypatch.setenv("MAP_UNSORTED_MEDIA_STEP_AVOID_NODES", "node-c.example, node-d.example")

    assert unsorted_media_intake_step_pod_settings().avoid_nodes == (
        "node-c.example",
        "node-d.example",
    )

    monkeypatch.setenv("MAP_UNSORTED_MEDIA_STEP_AVOID_NODES", "")

    assert unsorted_media_intake_step_pod_settings().avoid_nodes == ()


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
