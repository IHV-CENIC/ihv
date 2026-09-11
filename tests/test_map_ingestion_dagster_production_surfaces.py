"""Regression coverage for Dagster production module export boundaries."""

from __future__ import annotations

from inspect import signature
from pathlib import Path

import pytest

from ingestion.dagster import (
    dagster_cluster_smoke,
    dagster_cluster_smoke_payloads,
    dagster_production_payloads,
)


def test_dagster_production_payloads_exposes_only_stage_operations() -> None:
    """The production payload owner should not re-export stage implementation helpers."""

    for name in (
        "apply_publish_report",
        "build_asset_organization_report",
        "build_derivative_generation_report",
        "build_spatial_classification_report",
        "build_storage_location_report",
        "catalog_store_from_config",
        "positive_int_or_none",
        "write_configured_report",
    ):
        assert name not in dagster_production_payloads.__dict__
    assert set(dagster_production_payloads.__all__) == {
        "asset_organization_report_output",
        "derivative_generation_report_output",
        "publish_report_output",
        "spatial_classification_report_output",
        "stac_registration_report_output",
        "storage_location_report_output",
    }


def test_dagster_production_workflow_and_results_have_direct_owners() -> None:
    """Keep effectful stage execution separate from pure final-result shaping."""

    from ingestion.dagster import dagster_production_results, dagster_production_workflow

    for name in (
        "asset_organization_report_output",
        "derivative_generation_report_output",
        "publish_report_output",
        "spatial_classification_report_output",
        "stac_registration_report_output",
        "storage_location_report_output",
        "production_pipeline_sequence",
        "report_stage_output",
        "production_ingestion_result",
    ):
        assert name not in dagster_production_results.__dict__
    assert set(dagster_production_results.__all__) == {
        "PRODUCTION_STAGE_REPORT_PATH_KEYS",
        "PRODUCTION_STAGE_REPORT_PATHS",
        "PRODUCTION_STAGE_SUMMARIES",
        "ProductionStageOutputs",
        "production_ingestion_result_from_stage_outputs",
    }
    for name in (
        "ProductionStageOutputs",
        "asset_organization_report_output",
        "derivative_generation_report_output",
        "production_ingestion_result_from_stage_outputs",
        "publish_report_output",
        "report_stage_output",
        "spatial_classification_report_output",
        "stac_registration_report_output",
        "storage_location_report_output",
    ):
        assert name not in dagster_production_workflow.__dict__
    assert dagster_production_workflow.__all__ == ["production_ingestion_result"]
    assert not Path("ingestion/dagster_pipeline_results.py").exists()


def test_dagster_guidance_exposes_only_guidance_operations() -> None:
    """Guidance rendering should not re-export the canonical pipeline sequence helpers."""

    from ingestion.dagster import dagster_guidance

    for name in (
        "PRODUCTION_PIPELINE_STAGES",
        "production_pipeline_sequence",
        "production_pipeline_stage",
    ):
        assert name not in dagster_guidance.__dict__
    assert set(dagster_guidance.__all__) == {
        "STANDALONE_DAGSTER_SURFACES",
        "production_ingestion_preview",
        "production_pipeline_sequence_markdown",
        "production_stage_preview",
    }


def test_dagster_production_config_exposes_only_defaults_and_paths() -> None:
    """Production config should not re-export environment or source-default helpers."""

    from ingestion.dagster import dagster_production_config

    for name in (
        "os",
        "DEFAULT_CLUSTER_BOUNDARY_SOURCE",
        "bool_env",
        "int_env",
        "DEFAULT_SORTED_PREFIX",
    ):
        assert name not in dagster_production_config.__dict__
    assert set(dagster_production_config.__all__) == {
        "MAP_PRODUCTION_INGESTION_DEFAULTS",
        "PRODUCTION_REPORT_DIR",
        "PRODUCTION_REPORT_OUTPUT_DEFAULTS",
        "map_production_ingestion_defaults",
        "production_report_path",
    }


def test_dagster_production_run_config_exposes_only_the_builder() -> None:
    """The production run-config owner should not re-export assembly dependencies."""

    from ingestion.dagster import dagster_production_run_config

    for name in (
        "os",
        "bool_env",
        "int_env",
        "MAP_PRODUCTION_INGESTION_DEFAULTS",
        "production_report_path",
        "PRODUCTION_STAGE_CONFIG_FIELD_GROUPS",
        "ops_run_config",
        "review_unsorted_intake_config",
    ):
        assert name not in dagster_production_run_config.__dict__
    assert dagster_production_run_config.__all__ == ["map_production_ingestion_run_config"]


def test_dagster_production_stage_schemas_exposes_only_schema_constants() -> None:
    """The stage-schema owner should not re-export schema assembly dependencies."""

    pytest.importorskip("dagster")
    from ingestion.dagster import dagster_production_stage_schemas

    for name in (
        "Any",
        "ASSET_ORGANIZATION_CONFIG_FIELDS",
        "Bool",
        "DERIVATIVE_PLANNING_CONFIG_FIELDS",
        "Iterable",
        "Int",
        "MAP_PRODUCTION_INGESTION_DEFAULTS",
        "PRODUCTION_FIELD_TYPES",
        "PUBLISH_DECISION_CONFIG_FIELDS",
        "SPATIAL_CLASSIFICATION_CONFIG_FIELDS",
        "STAC_REGISTRATION_CONFIG_FIELDS",
        "STORAGE_LOCATIONS_CONFIG_FIELDS",
        "String",
        "config_schema_from_defaults",
    ):
        assert name not in dagster_production_stage_schemas.__dict__
    assert set(dagster_production_stage_schemas.__all__) == {
        "ASSET_ORGANIZATION_CONFIG_SCHEMA",
        "DERIVATIVE_PLANNING_CONFIG_SCHEMA",
        "PUBLISH_DECISION_CONFIG_SCHEMA",
        "SPATIAL_CLASSIFICATION_CONFIG_SCHEMA",
        "STAC_REGISTRATION_CONFIG_SCHEMA",
        "STORAGE_LOCATIONS_CONFIG_SCHEMA",
    }


def test_dagster_production_assets_exposes_only_asset_declarations() -> None:
    """Keep production asset declarations separate from imported implementation helpers."""

    pytest.importorskip("dagster")
    from ingestion.dagster import dagster_production_assets

    for name in (
        "unsorted_intake_report_output",
        "asset_organization_report_output",
        "derivative_generation_report_output",
        "publish_report_output",
        "spatial_classification_report_output",
        "stac_registration_report_output",
        "storage_location_report_output",
        "runtime_config_from_defaults",
        "registration_publish_report",
        "registration_store_overrides",
        "stage_output_path",
        "production_pipeline_metadata",
        "production_stage_output",
        "ASSET_ORGANIZATION_CONFIG_SCHEMA",
        "DERIVATIVE_PLANNING_CONFIG_SCHEMA",
        "PUBLISH_DECISION_CONFIG_SCHEMA",
        "SPATIAL_CLASSIFICATION_CONFIG_SCHEMA",
        "STAC_REGISTRATION_CONFIG_SCHEMA",
        "STORAGE_LOCATIONS_CONFIG_SCHEMA",
        "UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA",
        "UNSORTED_REVIEW_INTAKE_DEFAULTS",
    ):
        assert name not in dagster_production_assets.__dict__
    assert set(dagster_production_assets.__all__) == {
        "PRODUCTION_PIPELINE_ASSETS",
        "map_ingestion_01_unsorted_intake",
        "map_ingestion_02_spatial_classification",
        "map_ingestion_03_asset_organization",
        "map_ingestion_04_derivative_planning",
        "map_ingestion_05_storage_locations",
        "map_ingestion_06_stac_registration",
        "map_ingestion_07_publish_decision",
    }


def test_dagster_production_outputs_exposes_only_output_helpers() -> None:
    """Production output helpers should not re-export pipeline implementation primitives."""

    pytest.importorskip("dagster")
    from ingestion.dagster import dagster_production_outputs

    for name in (
        "production_pipeline_sequence_markdown",
        "production_stage_preview",
        "PRODUCTION_STAGE_REPORT_PATH_KEYS",
        "production_pipeline_stage",
        "report_stage_metadata",
        "report_stage_output",
    ):
        assert name not in dagster_production_outputs.__dict__
    assert set(dagster_production_outputs.__all__) == {
        "production_pipeline_metadata",
        "production_stage_report_path_metadata",
        "production_stage_metadata",
        "production_stage_output",
    }
    assert tuple(
        signature(dagster_production_outputs.production_stage_metadata).parameters
    ) == (
        "asset_name",
        "output",
    )


def test_dagster_production_summary_exposes_only_the_stage_eight_asset() -> None:
    """The summary adapter should not re-export result-shaping implementation helpers."""

    pytest.importorskip("dagster")
    from ingestion.dagster import dagster_production_summary_asset

    for name in (
        "production_ingestion_preview",
        "ProductionStageOutputs",
        "production_ingestion_result_from_stage_outputs",
        "stage_output_path",
        "production_pipeline_metadata",
        "production_stage_report_path_metadata",
    ):
        assert name not in dagster_production_summary_asset.__dict__
    assert dagster_production_summary_asset.__all__ == ["map_ingestion_08_pipeline_summary"]


def test_dagster_cluster_smoke_exposes_only_smoke_operations() -> None:
    """The cluster-smoke owner should not re-export workflow implementation helpers."""

    for name in (
        "cluster_smoke_payload",
        "cluster_smoke_review_request",
        "is_ready_sorting_candidate",
        "report_set_id",
        "review_table_output",
        "sorted_registration_output",
        "write_review_action_workflow",
    ):
        assert name not in dagster_cluster_smoke.__dict__
    assert set(dagster_cluster_smoke.__all__) == {
        "cluster_smoke_result",
        "ready_sorting_candidate_ids",
    }


def test_dagster_cluster_smoke_payloads_exposes_only_payload_operations() -> None:
    """The smoke payload owner should not re-export output or request helpers."""

    assert "ReviewActionWorkflowRequest" not in dagster_cluster_smoke_payloads.__dict__
    assert "json_report_output" not in dagster_cluster_smoke_payloads.__dict__
    assert set(dagster_cluster_smoke_payloads.__all__) == {
        "cluster_smoke_payload",
        "cluster_smoke_preview",
        "cluster_smoke_review_request",
    }
