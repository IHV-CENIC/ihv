"""Dagster sorted and unsorted per-set run-config regressions."""

from __future__ import annotations

from typing import Any
from subprocess import CompletedProcess

import pytest

from storage.s3 import s3_cli
from ingestion.storage.s3_text_objects import load_s3_text_object
from ingestion.intake.unsorted_intake_sidecar_gps import sidecar_gps_metadata

from ingestion.dagster.dagster_artifact_config import DEFAULT_DAGSTER_S3_ARTIFACT_ROOT
from ingestion.dagster.dagster_run_config import (
    sorted_media_metadata_run_config,
    unsorted_media_review_table_run_config,
    unsorted_review_intake_defaults,
)
from ingestion.dagster.dagster_step_config import media_step_pod_settings
from tests.support.map_ingestion_dagster_test_support import (
    dagster_op_config,
    dagster_op_names,
)


def test_review_defaults_parse_large_dji_gps_sidecars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Normal DJI video telemetry must survive the review loader's byte limit."""

    point = b"[latitude: 38.5001] [longitude: -122.4001]\n"
    payload = b" " * 4_700_000 + point
    monkeypatch.setattr(
        s3_cli,
        "run_aws_cli_bytes",
        lambda command: CompletedProcess(command, 0, stdout=payload, stderr=b""),
    )
    config = dagster_op_config(
        unsorted_media_review_table_run_config(), "unsorted_intake_extract_set"
    )
    result = sidecar_gps_metadata(
        "ihv-cenic",
        "capture.SRT",
        ".srt",
        None,
        config["max_sidecar_bytes"],
        True,
        load_s3_text_object,
    )
    assert result["parsed"] is True
    assert result["point_count"] == 1
    assert result["points"] == [[-122.4001, 38.5001]]


def test_unsorted_review_table_run_config_is_zero_config_ready() -> None:
    """The review-table job should materialize report and table artifacts together."""

    run_config = unsorted_media_review_table_run_config()

    assert dagster_op_names(run_config) == {
        "reviewed_coverage_after_intake",
        "unsorted_intake_extract_set",
        "unsorted_intake_merge_sets",
        "unsorted_intake_set_paths",
    }
    execution_config = run_config["execution"]["config"]
    assert execution_config["max_concurrent"] == 12
    assert execution_config["step_k8s_config"]["job_spec_config"]["backoff_limit"] == 2
    intake = dagster_op_config(run_config, "unsorted_intake_extract_set")
    assert intake["max_sets"] == 0
    assert intake["max_sidecar_bytes"] == 8_000_000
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
    assert intake["boundary_source"] == "postgis://gis/map_catalog_boundaries"
    assert intake["record_extractor_outputs"] is False
    assert intake["extractor_local_root"] == ""
    assert intake["max_extractor_output_bytes"] == 64_000
    assert intake["output_path"].endswith("unsorted-media-intake-full.json")
    coverage = dagster_op_config(run_config, "reviewed_coverage_after_intake")
    assert coverage["manifest_path"].endswith("ingestion/config/reviewed_capture_scans.json")
    assert coverage["output_path"].endswith("reviewed-capture-coverage.json")
    review = dagster_op_config(run_config, "unsorted_intake_merge_sets")
    assert review["output_base_path"].endswith("unsorted-media-review-table")
    assert review["final_report_root"] == f"{DEFAULT_DAGSTER_S3_ARTIFACT_ROOT}/reports"


def test_unsorted_review_asset_defaults_parse_gps_evidence() -> None:
    """Materializing the unsorted review asset directly should be review-useful."""

    defaults = unsorted_review_intake_defaults()

    assert defaults["max_sets"] == 0
    assert defaults["max_sidecar_bytes"] == 8_000_000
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
    assert defaults["boundary_source"] == "postgis://gis/map_catalog_boundaries"
    assert defaults["record_extractor_outputs"] is False
    assert defaults["extractor_local_root"] == ""
    assert defaults["max_extractor_output_bytes"] == 64_000


def test_sorted_metadata_run_config_parses_gps_evidence_without_extractors() -> None:
    """The sorted metadata job should verify GPS evidence without full extractors."""

    run_config = sorted_media_metadata_run_config()
    config = dagster_op_config(run_config, "sorted_metadata_extract_set")

    assert config["max_sidecar_bytes"] == 8_000_000
    assert config["parse_sidecar_content"] is True
    assert config["boundary_source"] == "postgis://gis/map_catalog_boundaries"
    assert config["parse_embedded_gps_content"] is True
    assert config["max_embedded_gps_files_per_set"] == 0
    assert config["max_embedded_gps_sets"] == 0
    assert config["max_embedded_gps_media_bytes"] == 0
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

    default_settings = media_step_pod_settings("unsorted")
    assert default_settings.max_concurrent == 12
    assert default_settings.backoff_limit == 2
    assert default_settings.active_deadline_seconds == 0
    assert default_settings.avoid_nodes == ()

    unsorted_avoid_nodes = "node-a.example,node-b.example,,"
    monkeypatch.setenv("MAP_UNSORTED_MEDIA_STEP_AVOID_NODES", unsorted_avoid_nodes)
    monkeypatch.setenv("MAP_UNSORTED_MEDIA_SET_POD_CONCURRENCY", "7")
    monkeypatch.setenv("MAP_UNSORTED_MEDIA_STEP_BACKOFF_LIMIT", "4")
    monkeypatch.setenv("MAP_UNSORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS", "2400")

    settings = media_step_pod_settings("unsorted")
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

    assert media_step_pod_settings("unsorted").avoid_nodes == (
        "node-c.example",
        "node-d.example",
    )

    monkeypatch.setenv("MAP_UNSORTED_MEDIA_STEP_AVOID_NODES", "")

    assert media_step_pod_settings("unsorted").avoid_nodes == ()


def test_media_step_pod_settings_rejects_unknown_kinds() -> None:
    """Fail closed before routing a Dagster job through an arbitrary environment family."""

    unsupported_kind: Any = "review"

    with pytest.raises(ValueError, match="unsupported media step kind: review"):
        media_step_pod_settings(unsupported_kind)
