"""Parallel Dagster job for unsorted-media intake extraction.

The module exposes only its job and op declarations; report, configuration, preview, and
intake-processing helpers remain private dependencies of those declarations.
"""

from __future__ import annotations

import json
from functools import partial
from pathlib import Path
from typing import Any

from ingestion.dagster.config.run_config import (
    unsorted_media_review_table_run_config as _unsorted_media_review_table_run_config,
)
from ingestion.dagster.config.schema import (
    runtime_config_from_defaults as _runtime_config_from_defaults,
)
from ingestion.dagster.reports.asset_payloads import (
    unsorted_intake_options as _unsorted_intake_options,
)
from ingestion.dagster.reports.coordination import (
    acquire_report_operation_lock as _acquire_report_operation_lock,
)
from ingestion.dagster.reports.coordination import (
    release_report_operation_lock as _release_report_operation_lock,
)
from ingestion.dagster.reports.media_report_previews import (
    unsorted_media_intake_preview as _unsorted_media_intake_preview,
)
from ingestion.dagster.reports.parallel_report_sets import (
    ParallelReportWorkflow as _ParallelReportWorkflow,
)
from ingestion.dagster.reports.parallel_report_sets import (
    report_run_observed_at as _report_run_observed_at,
)
from ingestion.dagster.reports.stage_metadata import (
    report_stage_metadata as _report_stage_metadata,
)
from ingestion.dagster.reports.stage_outputs import (
    report_stage_output as _report_stage_output,
)
from ingestion.dagster.reports.writers import (
    write_configured_report as _write_configured_report,
)
from ingestion.dagster.review.operator_schemas import (
    REVIEWED_COVERAGE_CONFIG_SCHEMA as _REVIEWED_COVERAGE_CONFIG_SCHEMA,
)
from ingestion.dagster.review.operator_schemas import (
    UNSORTED_REVIEW_TABLE_PARALLEL_CONFIG_SCHEMA as _UNSORTED_CONFIG_SCHEMA,
)
from ingestion.dagster.review.operator_schemas import (
    UNSORTED_REVIEW_TABLE_PARALLEL_DEFAULTS as _UNSORTED_DEFAULTS,
)
from ingestion.intake.unsorted.report import (
    build_unsorted_media_intake_report_for_set as _build_unsorted_report_for_set,
)
from ingestion.intake.unsorted.report import (
    discover_unsorted_media_intake_sets as _discover_unsorted_sets,
)
from ingestion.intake.unsorted.report import (
    merge_unsorted_media_intake_reports as _merge_unsorted_reports,
)
from ingestion.media.capture.coverage_review import (
    estimate_reviewed_sets as _estimate_reviewed_sets,
)
from ingestion.media.capture.gallery import publish_report_gallery as _publish_report_gallery
from ingestion.review.table.artifacts import (
    write_unsorted_review_table_artifacts as _write_unsorted_review_table_artifacts,
)
from ingestion.storage.report_artifacts import (
    read_json_reports as _read_json_reports,
)
from ingestion.storage.s3_report_artifacts import (
    publish_local_artifacts_to_s3 as _publish_local_artifacts_to_s3,
)

from dagster import (  # type: ignore[import-not-found]
    AssetMaterialization,
    DynamicOut,
    MetadataValue,
    Out,
    Output,
    job,
    multiprocess_executor,
    op,
)

try:
    from ingestion.dagster.jobs.k8s_executor import (
        k8s_job_executor as _k8s_job_executor,
    )
except ImportError:  # pragma: no cover - local Dagster-only installs are optional.
    _k8s_job_executor = multiprocess_executor

_unsorted_review_config = partial(
    _runtime_config_from_defaults,
    _UNSORTED_DEFAULTS,
)


_UNSORTED_WORKFLOW = _ParallelReportWorkflow(
    config_from_op=_unsorted_review_config,
    options_from_config=_unsorted_intake_options,
    discover_sets=_discover_unsorted_sets,
    build_report=_build_unsorted_report_for_set,
    media_kind="unsorted media",
    partial_label="unsorted intake",
    gallery_state="unsorted",
)


@op(name="unsorted_intake_operation_lock", out=Out(str))
def _unsorted_intake_operation_lock(context) -> str:
    """Wait for the backup uploader and lock the shared S3 inventory."""

    return _acquire_report_operation_lock(context, "unsorted-media-report")


@op(
    config_schema=_UNSORTED_CONFIG_SCHEMA,
    out=DynamicOut(str),
)
def unsorted_intake_set_paths(context, coordination_token: str) -> Any:
    """Emit one dynamic output for each unsorted-media set path."""

    yield from _UNSORTED_WORKFLOW.emit_set_paths(context, coordination_token)


@op(
    config_schema=_UNSORTED_CONFIG_SCHEMA,
    out=Out(str),
)
def unsorted_intake_extract_set(context, relative_set_path: str) -> str:
    """Extract intake metadata for one unsorted-media set."""

    return _UNSORTED_WORKFLOW.extract_set(context, relative_set_path)


@op(
    config_schema=_UNSORTED_CONFIG_SCHEMA,
    out=Out(dict),
)
def unsorted_intake_merge_sets(
    context,
    coordination_token: str,
    partial_report_paths: list[str],
) -> Any:
    """Merge per-set intake reports and write the review-table artifacts.

    Args:
        context: Dagster execution context providing merge-stage configuration.
        coordination_token: Token for the report operation lock held by this run.
        partial_report_paths: Paths emitted by the per-set extraction operations.

    Yields:
        Intake and review-table materializations followed by their compact combined output,
        retaining review-table fields and canonical intake-stage metadata.
    """

    try:
        config = _unsorted_review_config(context.op_config)
        partial_reports = _read_json_reports(sorted(partial_report_paths))
        report = _merge_unsorted_reports(
            partial_reports,
            _unsorted_intake_options(config),
        )
        output_path, report = _write_configured_report(config, "output_path", report)
        _publish_report_gallery(
            report,
            "unsorted",
            complete=not config.get("max_sets"),
            boundary_source=config.get("boundary_source"),
            observed_at=_report_run_observed_at(context),
        )
        artifacts = _write_unsorted_review_table_artifacts(
            str(output_path),
            str(config["output_base_path"]),
        )
        published_artifacts = _publish_local_artifacts_to_s3(
            {
                "unsorted_intake": output_path,
                "review_table_markdown": artifacts["markdown_path"],
                "review_table_csv": artifacts["csv_path"],
                "review_table_decisions_csv": artifacts["review_csv_path"],
                "review_table_json": artifacts["json_path"],
            },
            config.get("final_report_root"),
        )
        intake_output = _report_stage_output(output_path, report)
        intake_metadata = {
            **_report_stage_metadata(
                intake_output,
                _unsorted_media_intake_preview(report),
            ),
            "partial_report_count": MetadataValue.int(len(partial_reports)),
        }
        table_metadata = {
            "markdown_path": MetadataValue.path(artifacts["markdown_path"]),
            "csv_path": MetadataValue.path(artifacts["csv_path"]),
            "review_csv_path": MetadataValue.path(artifacts["review_csv_path"]),
            "json_path": MetadataValue.path(artifacts["json_path"]),
            "summary": MetadataValue.json(artifacts["summary"]),
            "preview": MetadataValue.md(artifacts["preview"]),
            "review_table": MetadataValue.md(artifacts["preview"]),
        }
        if published_artifacts:
            intake_metadata["s3_reports"] = MetadataValue.json(published_artifacts)
            table_metadata["s3_reports"] = MetadataValue.json(published_artifacts)
        yield AssetMaterialization(
            asset_key="operator_review_unsorted_intake",
            metadata=intake_metadata,
        )
        yield AssetMaterialization(
            asset_key="operator_review_table",
            metadata=table_metadata,
        )
        yield Output(
            {
                "unsorted_intake": intake_output,
                "unsorted_review_table": artifacts,
                "published_artifacts": published_artifacts,
            },
            metadata={
                **intake_metadata,
                "review_table_markdown_path": table_metadata["markdown_path"],
                "review_table_summary": table_metadata["summary"],
            },
        )
    finally:
        _release_report_operation_lock(context, coordination_token)


@op(config_schema=_REVIEWED_COVERAGE_CONFIG_SCHEMA, out=Out(dict))
def reviewed_coverage_after_intake(context, intake_output: dict[str, Any]) -> Any:
    """Regenerate reviewed individual and same-day union areas after intake."""

    config = context.op_config
    manifest = json.loads(Path(config["manifest_path"]).read_text(encoding="utf-8"))
    report = _estimate_reviewed_sets(manifest)
    report["intake_report_uri"] = intake_output["published_artifacts"].get(
        "unsorted_intake", intake_output["unsorted_intake"]["output_path"]
    )
    report["intake_run_id"] = context.run_id
    output_path, report = _write_configured_report(config, "output_path", report)
    published = _publish_local_artifacts_to_s3(
        {"reviewed_capture_coverage": output_path},
        config["final_report_root"],
    )
    output = _report_stage_output(output_path, report)
    metadata = {
        "output_path": MetadataValue.path(str(output_path)),
        "reviewed_sets": MetadataValue.int(len(report["sets"])),
        "same_day_groups": MetadataValue.int(len(report["groups"])),
    }
    if published:
        metadata["s3_reports"] = MetadataValue.json(published)
    yield AssetMaterialization(asset_key="reviewed_capture_coverage", metadata=metadata)
    yield Output({"report": output, "published_artifacts": published}, metadata=metadata)


@job(
    executor_def=_k8s_job_executor,
    config=_unsorted_media_review_table_run_config(),
)
def operator_review_table_job() -> None:
    """Refresh unsorted intake by processing each set in its own step pod."""

    coordination_token = _unsorted_intake_operation_lock()
    partial_reports = unsorted_intake_set_paths(coordination_token).map(
        unsorted_intake_extract_set
    )
    intake_output = unsorted_intake_merge_sets(coordination_token, partial_reports.collect())
    reviewed_coverage_after_intake(intake_output)


__all__ = [
    "operator_review_table_job",
    "reviewed_coverage_after_intake",
    "unsorted_intake_extract_set",
    "unsorted_intake_merge_sets",
    "unsorted_intake_set_paths",
]
