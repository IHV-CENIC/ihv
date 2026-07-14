"""Tests for the map-ingestion Dagster production pipeline assets."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from map.ingestion import (
    dagster_cluster_smoke,
    dagster_cluster_smoke_payloads,
    dagster_production_payloads,
)
from map.ingestion.dagster_cluster_smoke import ready_sorting_candidate_ids
from map.ingestion.dagster_cluster_smoke_payloads import cluster_smoke_preview
from map.ingestion.dagster_guidance import (
    operator_guide_markdown,
    operator_guide_payload,
    production_pipeline_sequence_markdown,
)
from map.ingestion.dagster_pipeline_results import production_ingestion_result
from map.ingestion.dagster_production_sequence import production_pipeline_sequence
from map.ingestion.dagster_production_run_config import map_production_ingestion_run_config
from tests.map_ingestion_dagster_test_support import (
    dagster_op_names,
    dagster_op_config,
    load_optional_dagster_definitions,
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


def test_dagster_pipeline_results_exposes_only_result_contracts() -> None:
    """The result-shaping owner should not re-export stage implementation helpers."""

    from map.ingestion import dagster_pipeline_results

    for name in (
        "asset_organization_report_output",
        "derivative_generation_report_output",
        "publish_report_output",
        "spatial_classification_report_output",
        "stac_registration_report_output",
        "storage_location_report_output",
        "production_pipeline_sequence",
        "report_stage_output",
    ):
        assert name not in dagster_pipeline_results.__dict__
    assert set(dagster_pipeline_results.__all__) == {
        "PRODUCTION_STAGE_REPORT_PATH_KEYS",
        "PRODUCTION_STAGE_REPORT_PATHS",
        "PRODUCTION_STAGE_SUMMARIES",
        "ProductionStageOutputs",
        "production_ingestion_result",
        "production_ingestion_result_from_stage_outputs",
    }


def test_dagster_guidance_exposes_only_guidance_operations() -> None:
    """Guidance rendering should not re-export the canonical pipeline sequence helpers."""

    from map.ingestion import dagster_guidance

    for name in (
        "PRODUCTION_PIPELINE_STAGES",
        "production_pipeline_sequence",
        "production_pipeline_stage",
    ):
        assert name not in dagster_guidance.__dict__
    assert set(dagster_guidance.__all__) == {
        "STANDALONE_DAGSTER_SURFACES",
        "operator_guide_markdown",
        "operator_guide_payload",
        "production_ingestion_preview",
        "production_pipeline_sequence_markdown",
        "production_stage_preview",
    }


def test_dagster_production_config_exposes_only_defaults_and_paths() -> None:
    """Production config should not re-export environment or source-default helpers."""

    from map.ingestion import dagster_production_config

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

    from map.ingestion import dagster_production_run_config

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
    from map.ingestion import dagster_production_stage_schemas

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
    from map.ingestion import dagster_production_assets

    for name in (
        "unsorted_intake_report_output",
        "asset_organization_report_output",
        "derivative_generation_report_output",
        "publish_report_output",
        "spatial_classification_report_output",
        "stac_registration_report_output",
        "storage_location_report_output",
        "operator_guide_markdown",
        "operator_guide_payload",
        "production_config_from_context",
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
        "map_ingestion_00_start_here",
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
    from map.ingestion import dagster_production_outputs

    for name in (
        "production_pipeline_sequence_markdown",
        "production_stage_preview",
        "PRODUCTION_STAGE_REPORT_PATH_KEYS",
        "production_pipeline_stage",
        "report_stage_output",
    ):
        assert name not in dagster_production_outputs.__dict__
    assert set(dagster_production_outputs.__all__) == {
        "production_pipeline_metadata",
        "production_stage_report_path_metadata",
        "production_stage_metadata",
        "production_stage_output",
    }


def test_dagster_production_summary_exposes_only_the_stage_eight_asset() -> None:
    """The summary adapter should not re-export result-shaping implementation helpers."""

    pytest.importorskip("dagster")
    from map.ingestion import dagster_production_summary_asset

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


def test_production_start_here_dependency_is_lineage_only() -> None:
    """Stage 1 should not require a persisted guide payload to materialize."""

    definitions = load_optional_dagster_definitions()
    if definitions is None:
        return

    from dagster import AssetKey

    from map.ingestion.dagster_production_assets import map_ingestion_01_unsorted_intake

    asset_graph = definitions.get_repository_def().asset_graph
    stage_1 = AssetKey(["map_ingestion_01_unsorted_intake"])
    parent_keys = {key.to_user_string() for key in asset_graph.get(stage_1).parent_keys}
    guide_inputs = {
        input_def.name: input_def
        for input_def in map_ingestion_01_unsorted_intake.op.input_defs
    }

    assert parent_keys == {"map_ingestion_00_start_here"}
    assert guide_inputs["map_ingestion_00_start_here"].dagster_type.is_nothing


def test_production_ingestion_job_chains_report_outputs() -> None:
    """The production job should expose the report-driven catalog pipeline."""

    run_config = map_production_ingestion_run_config()

    assert dagster_op_names(run_config) == {
        "map_ingestion_02_spatial_classification",
        "map_ingestion_03_asset_organization",
        "map_ingestion_04_derivative_planning",
        "map_ingestion_05_storage_locations",
        "map_ingestion_06_stac_registration",
        "map_ingestion_07_publish_decision",
        "map_ingestion_01_unsorted_intake",
    }
    unsorted = dagster_op_config(run_config, "map_ingestion_01_unsorted_intake")
    spatial = dagster_op_config(run_config, "map_ingestion_02_spatial_classification")
    organization = dagster_op_config(run_config, "map_ingestion_03_asset_organization")
    derivatives = dagster_op_config(run_config, "map_ingestion_04_derivative_planning")
    storage = dagster_op_config(run_config, "map_ingestion_05_storage_locations")
    registration = dagster_op_config(run_config, "map_ingestion_06_stac_registration")
    publish = dagster_op_config(run_config, "map_ingestion_07_publish_decision")
    assert unsorted["output_path"].endswith("production-unsorted-intake.json")
    assert unsorted["parse_sidecar_content"] is True
    assert unsorted["parse_embedded_gps_content"] is True
    assert spatial["spatial_report_output_path"].endswith("production-unsorted-spatial.json")
    assert organization["asset_organization_output_path"].endswith(
        "production-unsorted-organized.json"
    )
    assert derivatives["derivative_report_output_path"].endswith(
        "production-unsorted-derivatives.json"
    )
    assert storage["storage_location_report_output_path"].endswith(
        "production-storage-locations.json"
    )
    assert registration["stac_registration_report_output_path"].endswith(
        "production-stac-registration.json"
    )
    assert publish["publish_report_output_path"].endswith("production-publish-report.json")
    assert publish["catalog_only"] is True
    assert registration["store_kind"] == "local"


def test_production_pipeline_sequence_is_readable() -> None:
    """Dagster previews should separate ordered pipeline assets from standalone jobs."""

    sequence = production_pipeline_sequence()
    markdown = production_pipeline_sequence_markdown()
    guide = operator_guide_payload()
    guide_markdown = operator_guide_markdown()

    assert [stage["asset"] for stage in sequence] == [
        "map_ingestion_00_start_here",
        "map_ingestion_01_unsorted_intake",
        "map_ingestion_02_spatial_classification",
        "map_ingestion_03_asset_organization",
        "map_ingestion_04_derivative_planning",
        "map_ingestion_05_storage_locations",
        "map_ingestion_06_stac_registration",
        "map_ingestion_07_publish_decision",
        "map_ingestion_08_pipeline_summary",
    ]
    assert sequence[0]["stage"] == "0"
    assert sequence[0]["kind"] == "guide"
    assert (
        "`map_ingestion_production_pipeline_job` materializes the start-here guide" in markdown
    )
    assert "`standalone_validation_reports_job`" in markdown
    assert "`standalone_cluster_smoke_job`" in markdown
    assert "`standalone_validation`" in markdown
    assert "`standalone_smoke`" in markdown
    assert "Run this Dagster job" in guide_markdown
    assert "`map_ingestion_production_pipeline_job`" in guide_markdown
    assert guide["production_pipeline"] == sequence
    assert guide["standalone_jobs"][0]["group"] == "standalone_validation"


def test_cluster_smoke_payload_helpers_are_readable(tmp_path: Path) -> None:
    """Pure cluster-smoke helpers should stay testable outside Dagster."""

    report_path = tmp_path / "unsorted.json"
    report_path.write_text(
        json.dumps(
            {
                "sets": [
                    {
                        "set_id": "ready-one",
                        "sorting_candidate": {"status": "ready"},
                    },
                    {
                        "set_id": "needs-review",
                        "sorting_candidate": {"status": "needs_review"},
                    },
                    {
                        "set_id": "ready-two",
                        "sorting_candidate": {"status": "ready"},
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    assert ready_sorting_candidate_ids(str(report_path), 1) == ["ready-one"]
    assert ready_sorting_candidate_ids(str(report_path), 10) == [
        "ready-one",
        "ready-two",
    ]
    preview = cluster_smoke_preview(
        {
            "approved_set_ids": ["ready-one", "ready-two"],
            "copy_report": {"dry_run_operation_count": 2, "failed_operation_count": 0},
            "review_actions": {"ready_candidate_count": 2},
            "sorted_registration": {
                "registered_count": 1,
                "review_needed_count": 0,
            },
        }
    )

    assert "Map ingestion cluster smoke" in preview
    assert "Approved smoke sets: 2" in preview
    assert "Dry-run copy operations: 2" in preview


def test_production_ingestion_payload_writes_intermediate_reports(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The production payload helper should chain existing report builders."""

    intake_path = tmp_path / "intake.json"
    intake_path.write_text(json.dumps({"sets": []}), encoding="utf-8")
    config = {
        "spatial_report_output_path": str(tmp_path / "spatial.json"),
        "asset_organization_output_path": str(tmp_path / "organized.json"),
        "derivative_report_output_path": str(tmp_path / "derivatives.json"),
        "storage_location_report_output_path": str(tmp_path / "storage.json"),
        "stac_registration_report_output_path": str(tmp_path / "registered.json"),
        "publish_report_output_path": str(tmp_path / "publish.json"),
        "block_kml_dir": "GIS/IHV-current.kmz",
        "sorted_prefix": "IHV_UPLOAD/_sorted_data/BLOCKS",
        "asset_root": "IHV",
        "store_root": str(tmp_path / "catalog"),
        "store_kind": "local",
        "max_register_sets": 2,
        "catalog_only": True,
    }
    seen: dict[str, object] = {}

    def fake_spatial(report_path, *, boundary_source, sorted_prefix):
        seen["spatial"] = (str(report_path), boundary_source, sorted_prefix)
        return {
            "summary": {
                "spatial_classification": {"ready_set_count": 1},
            },
            "sets": [],
        }

    def fake_organize(report_path, *, root):
        seen["organize"] = (str(report_path), root)
        return {
            "summary": {
                "asset_organization": {"organized_set_count": 1},
            },
            "sets": [],
        }

    def fake_derivatives(report_path):
        seen["derivatives"] = str(report_path)
        return {
            "summary": {
                "derivative_generation": {"planned_job_count": 3},
            },
            "sets": [],
        }

    def fake_storage(report_path):
        seen["storage"] = str(report_path)
        return {
            "summary": {
                "raw_file_count": 2,
                "processed_location_count": 3,
            }
        }

    def fake_register(report_path, store, *, max_sets):
        seen["register"] = (str(report_path), store.root, max_sets)
        return {
            "summary": {
                "registered_dataset_count": 1,
                "skipped_set_count": 0,
            },
            "registered_dataset_ids": ["dataset-one"],
        }

    def fake_publish(report, store, *, catalog_only, report_uri):
        seen["publish"] = (
            report["registered_dataset_ids"],
            store.root,
            catalog_only,
            report_uri,
        )
        return {
            "summary": {
                "published_dataset_count": 0,
                "catalog_only_dataset_count": 1,
                "skipped_dataset_count": 0,
            },
            "catalog_only_dataset_ids": ["dataset-one"],
        }

    monkeypatch.setattr(
        "map.ingestion.spatial_classifier.build_spatial_classification_report",
        fake_spatial,
    )
    monkeypatch.setattr(
        "map.ingestion.asset_organizer.build_asset_organization_report",
        fake_organize,
    )
    monkeypatch.setattr(
        "map.ingestion.derivative_generator.build_derivative_generation_report",
        fake_derivatives,
    )
    monkeypatch.setattr(
        "map.ingestion.storage_locations.build_storage_location_report",
        fake_storage,
    )
    monkeypatch.setattr(
        "map.ingestion.stac_registrar.register_report_stac_items_from_path",
        fake_register,
    )
    monkeypatch.setattr(
        "map.ingestion.publish_service.apply_publish_report",
        fake_publish,
    )

    result = production_ingestion_result(config, intake_report_path=str(intake_path))

    assert seen == {
        "spatial": (
            str(intake_path),
            "GIS/IHV-current.kmz",
            "IHV_UPLOAD/_sorted_data/BLOCKS",
        ),
        "organize": (str(tmp_path / "spatial.json"), "IHV"),
        "derivatives": str(tmp_path / "organized.json"),
        "storage": str(tmp_path / "derivatives.json"),
        "register": (str(tmp_path / "derivatives.json"), tmp_path / "catalog", 2),
        "publish": (
            ["dataset-one"],
            tmp_path / "catalog",
            True,
            str(tmp_path / "registered.json"),
        ),
    }
    assert result["summary"]["derivative_generation"] == {"planned_job_count": 3}
    assert result["summary"]["storage_locations"]["raw_file_count"] == 2
    assert result["summary"]["stac_registration"]["registered_dataset_count"] == 1
    assert result["summary"]["publish"]["catalog_only_dataset_count"] == 1
    assert json.loads((tmp_path / "registered.json").read_text(encoding="utf-8"))[
        "registered_dataset_ids"
    ] == ["dataset-one"]
    assert json.loads((tmp_path / "storage.json").read_text(encoding="utf-8"))["summary"] == {
        "processed_location_count": 3,
        "raw_file_count": 2,
    }
    assert json.loads((tmp_path / "publish.json").read_text(encoding="utf-8"))[
        "catalog_only_dataset_ids"
    ] == ["dataset-one"]
