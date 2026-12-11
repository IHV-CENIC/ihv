"""Regression coverage for Dagster module export boundaries."""

from __future__ import annotations

import ast
from importlib.util import find_spec
from pathlib import Path

import pytest

from ingestion.dagster import (
    dagster_asset_payloads,
    dagster_media_report_previews,
    dagster_registration_preview,
    dagster_report_writers,
    dagster_validation_preview,
)
from ingestion.storage import report_artifacts, s3_report_artifacts


def test_report_artifacts_and_report_coordination_have_direct_boundaries() -> None:
    """Keep generic dispatch, S3 transport, and report coordination separate."""

    for name in (
        "ArtifactLocation",
        "join_artifact_uri",
        "publish_local_artifacts_to_s3",
        "read_json_report",
        "read_json_reports",
        "read_optional_json_report",
        "write_json_report",
        "write_optional_json_report",
    ):
        assert name not in dagster_report_writers.__dict__
    assert set(dagster_report_writers.__all__) == {
        "partial_report_artifact_path",
        "set_mapping_key",
        "write_configured_report",
    }
    assert report_artifacts.__all__ == [
        "ArtifactLocation",
        "join_artifact_uri",
        "read_json_report",
        "read_json_reports",
        "read_optional_json_report",
        "write_json_report",
        "write_optional_json_report",
    ]
    assert s3_report_artifacts.__all__ == [
        "publish_local_artifacts_to_s3",
        "read_json_report",
        "read_json_reports",
        "write_json_report",
    ]
    for name in (
        "AWS_CLI_RETRY_ATTEMPTS",
        "AWS_CLI_RETRY_DELAY_SECONDS",
        "publish_local_artifacts_to_s3",
        "time",
    ):
        assert name not in report_artifacts.__dict__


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


def test_dagster_previews_have_direct_materialization_owners() -> None:
    """Keep media, registration, and validation rendering on direct owners."""

    for name in (
        "Any",
        "Mapping",
        "report_source",
        "sorting_candidate",
        "sorting_candidate_reasons",
        "sorting_candidate_status",
        "sorted_media_store_root_default",
    ):
        assert name not in dagster_media_report_previews.__dict__
        assert name not in dagster_registration_preview.__dict__
        assert name not in dagster_validation_preview.__dict__
    assert dagster_media_report_previews.__all__ == [
        "sorted_media_metadata_preview",
        "unsorted_media_intake_preview",
    ]
    assert dagster_registration_preview.__all__ == ["sorted_media_registration_preview"]
    assert dagster_validation_preview.__all__ == ["map_validation_reports_preview"]
    assert "human_readable_bytes" not in dagster_media_report_previews.__dict__
    assert "source_uri" not in dagster_registration_preview.__dict__
    assert not Path("ingestion/dagster_previews.py").exists()

    direct_consumers = {
        "ingestion/dagster/dagster_operator_review_assets.py": "dagster_media_report_previews",
        ("ingestion/dagster/dagster_sorted_metadata_parallel.py"): (
            "dagster_media_report_previews"
        ),
        ("ingestion/dagster/dagster_standalone_sorted_assets.py"): (
            "dagster_media_report_previews"
        ),
        ("ingestion/dagster/dagster_standalone_validation_assets.py"): (
            "dagster_validation_preview"
        ),
        ("ingestion/dagster/dagster_unsorted_intake_parallel.py"): (
            "dagster_media_report_previews"
        ),
    }
    for path, owner in direct_consumers.items():
        source = Path(path).read_text(encoding="utf-8")
        assert f"from ingestion.dagster.{owner} import" in source
        assert "dagster_previews" not in source
    standalone_sorted_source = Path(
        "ingestion/dagster/dagster_standalone_sorted_assets.py"
    ).read_text(encoding="utf-8")
    assert "from ingestion.dagster.dagster_registration_preview import" in (
        standalone_sorted_source
    )


def test_dagster_outputs_exposes_only_file_backed_output_operations() -> None:
    """The file-backed output owner should not publish implementation imports."""

    from ingestion.dagster import dagster_outputs

    for name in ("json", "Path", "Any", "report_stage_output"):
        assert name not in dagster_outputs.__dict__
    assert set(dagster_outputs.__all__) == {
        "json_report_output",
        "review_table_output",
        "sorted_registration_output",
    }


def test_report_stage_payload_consumers_use_the_canonical_owner() -> None:
    """Specialized report outputs should not rebuild the shared stage payload."""

    for module_path in (
        "ingestion/dagster/dagster_outputs.py",
        "ingestion/dagster/dagster_sorted_extractor_assets.py",
        "ingestion/dagster/dagster_sorted_metadata_parallel.py",
        "ingestion/dagster/dagster_sorted_odm_assets.py",
        "ingestion/dagster/dagster_unsorted_intake_parallel.py",
    ):
        source = Path(module_path).read_text(encoding="utf-8")
        imports = (
            alias
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.ImportFrom)
            and node.module == "ingestion.dagster.dagster_stage_outputs"
            for alias in node.names
        )
        assert any(
            alias.name == "report_stage_output" and alias.asname == "_report_stage_output"
            for alias in imports
        )
        assert "_report_stage_output(" in source
        assert '"summary": dict(report.get("summary") or {})' not in source


def test_report_stage_metadata_consumers_use_the_canonical_owner() -> None:
    """Report materializations should share one path, summary, and preview projection."""

    for module_path in (
        "ingestion/dagster/dagster_production_outputs.py",
        "ingestion/dagster/dagster_sorted_metadata_parallel.py",
        "ingestion/dagster/dagster_standalone_outputs.py",
        "ingestion/dagster/dagster_unsorted_intake_parallel.py",
    ):
        source = Path(module_path).read_text(encoding="utf-8")
        assert "from ingestion.dagster.dagster_stage_metadata import" in source
        assert "report_stage_metadata as _report_stage_metadata" in source
        assert "_report_stage_metadata(" in source


def test_standalone_asset_aggregate_keeps_implementation_modules_private() -> None:
    """The standalone aggregate should expose asset wiring, not implementation modules."""

    pytest.importorskip("dagster")
    from ingestion.dagster import dagster_standalone_assets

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
    from ingestion.dagster import (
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
        "sorted_media_store_root_default",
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


def test_dagster_job_and_schedule_owners_are_direct() -> None:
    """Job construction and schedule policy should have separate owner surfaces."""

    pytest.importorskip("dagster")
    from ingestion.dagster import dagster_asset_jobs, dagster_schedules

    for name in (
        "map_cluster_smoke_run_config",
        "map_production_ingestion_run_config",
        "map_validation_reports_run_config",
        "sorted_media_metadata_run_config",
        "unsorted_media_review_table_run_config",
        "standalone_sorted_media_metadata_report_job",
        "operator_review_table_job",
    ):
        assert name not in dagster_asset_jobs.__dict__
    assert set(dagster_asset_jobs.__all__) == {
        "DagsterAssetJobs",
        "build_dagster_asset_jobs",
    }
    assert dagster_schedules.__all__ == ["build_dagster_schedules"]
    assert not Path("ingestion/dagster_jobs.py").exists()


def test_dagster_definitions_exposes_only_entrypoint_operations() -> None:
    """The optional definitions entrypoint should not re-export assembly dependencies."""

    from ingestion.dagster import dagster_defs

    for name in (
        "Definitions",
        "asset",
        "operator_review_actions",
        "operator_sorted_mismatch_corrections",
        "build_dagster_asset_jobs",
        "build_dagster_schedules",
        "build_unified_upload_watcher_sensor",
        "PRODUCTION_PIPELINE_ASSETS",
        "STANDALONE_DAGSTER_ASSET_SET",
        "STANDALONE_DAGSTER_ASSETS",
        "dagster_asset_jobs",
        "dagster_jobs",
        "dagster_schedules",
    ):
        assert name not in dagster_defs.__dict__
    assert set(dagster_defs.__all__) == {"defs", "load_definitions"}


def test_dagster_review_actions_exposes_only_the_asset_operation() -> None:
    """The review-action adapter should not re-export workflow implementation helpers."""

    from ingestion.dagster import dagster_review_actions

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
    from ingestion.dagster import (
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
            "report_stage_metadata",
            "report_stage_output",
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
            "report_stage_metadata",
            "report_stage_output",
            "write_sorted_media_tag_mismatch_reports",
            "k8s_job_executor",
        },
    }
    for module, private_names in module_private_names.items():
        assert private_names.isdisjoint(module.__dict__)

    assert set(dagster_unsorted_intake_parallel.__all__) == {
        "operator_review_table_job",
        "reviewed_coverage_after_intake",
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
    from ingestion.dagster import dagster_operator_schemas, dagster_review_action_config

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
        "REVIEWED_COVERAGE_CONFIG_SCHEMA",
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

    from ingestion.dagster import dagster_step_config

    assert "os" not in dagster_step_config.__dict__
    assert "int_env" not in dagster_step_config.__dict__
    assert dagster_step_config.__all__ == [
        "MediaStepKind",
        "MediaStepPodSettings",
        "media_step_pod_settings",
    ]
    for retired_accessor in (
        "sorted_media_metadata_step_pod_settings",
        "unsorted_media_intake_step_pod_settings",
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


def test_standalone_output_adapter_exposes_only_its_declared_operation() -> None:
    """The standalone output adapter should not re-export its canonical helper."""

    pytest.importorskip("dagster")
    from ingestion.dagster import dagster_standalone_outputs

    assert "report_stage_metadata" not in dagster_standalone_outputs.__dict__
    assert "report_stage_output" not in dagster_standalone_outputs.__dict__
    assert dagster_standalone_outputs.__all__ == ["standalone_report_output"]


def test_dagster_review_table_assets_use_the_canonical_writer_without_a_facade() -> None:
    """Keep both Dagster review-table surfaces on the documented artifact owner."""

    assert find_spec("ingestion.dagster_review_table_payloads") is None
    for module_path in (
        "ingestion/dagster/dagster_operator_review_assets.py",
        "ingestion/dagster/dagster_unsorted_intake_parallel.py",
    ):
        source = Path(module_path).read_text(encoding="utf-8")
        assert "dagster_review_table_payloads" not in source
        assert "from ingestion.review.review_table import" in source
        assert "write_unsorted_review_table_artifacts" in source
