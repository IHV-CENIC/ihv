"""Regression coverage for Dagster production pipeline assembly and guidance."""

from __future__ import annotations

from map.ingestion.dagster_guidance import (
    operator_guide_markdown,
    operator_guide_payload,
    production_pipeline_sequence_markdown,
)
from map.ingestion.dagster_production_run_config import map_production_ingestion_run_config
from map.ingestion.dagster_production_sequence import production_pipeline_sequence
from tests.map_ingestion_dagster_test_support import (
    dagster_op_config,
    dagster_op_names,
    load_optional_dagster_definitions,
)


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
