"""Parallel Dagster job for sorted-media metadata extraction.

The module exposes only its job and op declarations; report, configuration, preview, and
metadata helpers remain private dependencies of those declarations.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path as _Path
from typing import Any

from common.s3.uri import is_s3_uri as _is_s3_uri
from ingestion.dagster.config.run_config import (
    sorted_media_metadata_run_config as _sorted_media_metadata_run_config,
)
from ingestion.dagster.config.schema import (
    runtime_config_from_defaults as _runtime_config_from_defaults,
)
from ingestion.dagster.reports.asset_payloads import (
    sorted_metadata_options as _sorted_metadata_options,
)
from ingestion.dagster.reports.coordination import (
    acquire_report_operation_lock as _acquire_report_operation_lock,
)
from ingestion.dagster.reports.coordination import (
    release_report_operation_lock as _release_report_operation_lock,
)
from ingestion.dagster.reports.media_report_previews import (
    sorted_media_metadata_preview as _sorted_media_metadata_preview,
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
from ingestion.dagster.reports.stage_outputs import report_stage_output as _report_stage_output
from ingestion.dagster.reports.writers import (
    write_configured_report as _write_configured_report,
)
from ingestion.dagster.review.operator_schemas import (
    SORTED_MEDIA_METADATA_CONFIG_SCHEMA as _SORTED_METADATA_SCHEMA,
)
from ingestion.dagster.sorted.media_defaults import (
    SORTED_MEDIA_METADATA_REPORT_DEFAULTS as _SORTED_METADATA_DEFAULTS,
)
from ingestion.media.capture.gallery import publish_report_gallery as _publish_report_gallery
from ingestion.sorting.metadata_report.fanout import (
    build_sorted_media_metadata_report_for_set as _build_sorted_metadata_report_for_set,
)
from ingestion.sorting.metadata_report.fanout import (
    discover_sorted_media_metadata_sets as _discover_sorted_metadata_sets,
)
from ingestion.sorting.metadata_report.fanout import (
    merge_sorted_media_metadata_reports as _merge_sorted_metadata_reports,
)
from ingestion.sorting.mismatch.report import (
    write_sorted_media_tag_mismatch_reports as _write_sorted_media_tag_mismatch_reports,
)
from ingestion.sorting.sorted_media_set_relations import (
    write_sorted_media_set_relation_reports as _write_sorted_media_set_relation_reports,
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

_sorted_metadata_config = partial(
    _runtime_config_from_defaults,
    _SORTED_METADATA_DEFAULTS,
)


_SORTED_WORKFLOW = _ParallelReportWorkflow(
    config_from_op=_sorted_metadata_config,
    options_from_config=_sorted_metadata_options,
    discover_sets=_discover_sorted_metadata_sets,
    build_report=_build_sorted_metadata_report_for_set,
    media_kind="sorted media",
    partial_label="sorted metadata",
    gallery_state="sorted",
)


@op(name="sorted_metadata_operation_lock", out=Out(str))
def _sorted_metadata_operation_lock(context) -> str:
    """Wait for the backup uploader and lock the shared S3 inventory."""

    return _acquire_report_operation_lock(context, "sorted-media-report")


@op(
    config_schema=_SORTED_METADATA_SCHEMA,
    out=DynamicOut(str),
)
def sorted_metadata_set_paths(context, coordination_token: str) -> Any:
    """Emit one dynamic output for each sorted-media set parent path."""

    yield from _SORTED_WORKFLOW.emit_set_paths(context, coordination_token)


@op(
    config_schema=_SORTED_METADATA_SCHEMA,
    out=Out(str),
)
def sorted_metadata_extract_set(context, relative_set_path: str) -> str:
    """Extract metadata for one sorted-media set and write a partial report."""

    return _SORTED_WORKFLOW.extract_set(context, relative_set_path)


@op(
    config_schema=_SORTED_METADATA_SCHEMA,
    out=Out(dict),
)
def sorted_metadata_merge_sets(
    context,
    coordination_token: str,
    partial_report_paths: list[str],
) -> Any:
    """Merge per-set partial reports and write the standard sorted metadata report.

    Args:
        context: Dagster execution context providing merge-stage configuration.
        coordination_token: Token for the report operation lock held by this run.
        partial_report_paths: Paths emitted by the per-set extraction operations.

    Yields:
        A materialization for the standalone sorted report followed by the full merged report
        output, both carrying canonical stage metadata plus sorted-report details.
    """

    try:
        config = _sorted_metadata_config(context.op_config)
        if _is_s3_uri(str(config["output_path"])):
            raise ValueError(
                "Sorted metadata output_path must be local. "
                "use final_report_root for S3 publication"
            )
        partial_reports = _read_json_reports(sorted(partial_report_paths))
        report = _merge_sorted_metadata_reports(
            partial_reports,
            _sorted_metadata_options(config),
        )
        output_path, report = _write_configured_report(config, "output_path", report)
        _publish_report_gallery(
            report,
            "sorted",
            complete=True,
            boundary_source=config.get("boundary_source"),
            observed_at=_report_run_observed_at(context),
        )
        assert isinstance(output_path, _Path)  # The S3 configuration was rejected above.
        tag_mismatch_paths = _write_sorted_media_tag_mismatch_reports(
            report,
            output_path.with_name("sorted-media-tag-mismatches"),
        )
        set_relation_paths = _write_sorted_media_set_relation_reports(
            report,
            output_path.with_name("sorted-media-set-relations"),
        )
        published_artifacts = _publish_local_artifacts_to_s3(
            {
                "sorted_metadata": output_path,
                "tag_mismatch_json": tag_mismatch_paths["json"],
                "tag_mismatch_csv": tag_mismatch_paths["csv"],
                "tag_mismatch_markdown": tag_mismatch_paths["md"],
                "set_relations_json": set_relation_paths["json"],
                "set_relations_csv": set_relation_paths["csv"],
                "set_relations_markdown": set_relation_paths["md"],
            },
            config.get("final_report_root"),
        )
        tag_mismatch_report = report.get("set_validation") or {}
        stage_output = _report_stage_output(output_path, report)
        materialization_metadata = {
            **_report_stage_metadata(
                stage_output,
                _sorted_media_metadata_preview(report),
            ),
            "partial_report_count": MetadataValue.int(len(partial_reports)),
            "tag_mismatch_json_path": MetadataValue.path(str(tag_mismatch_paths["json"])),
            "tag_mismatch_csv_path": MetadataValue.path(str(tag_mismatch_paths["csv"])),
            "tag_mismatch_markdown_path": MetadataValue.path(str(tag_mismatch_paths["md"])),
            "tag_mismatch_count": MetadataValue.int(
                int(tag_mismatch_report.get("review_needed_set_count") or 0)
            ),
            "set_relations_json_path": MetadataValue.path(str(set_relation_paths["json"])),
            "set_relations_csv_path": MetadataValue.path(str(set_relation_paths["csv"])),
            "set_relations_markdown_path": MetadataValue.path(str(set_relation_paths["md"])),
        }
        if published_artifacts:
            materialization_metadata["s3_reports"] = MetadataValue.json(published_artifacts)
        yield AssetMaterialization(
            asset_key="standalone_sorted_media_metadata_report",
            metadata=materialization_metadata,
        )
        yield Output(
            report,
            metadata=materialization_metadata,
        )
    finally:
        _release_report_operation_lock(context, coordination_token)


@job(
    executor_def=_k8s_job_executor,
    config=_sorted_media_metadata_run_config(),
)
def standalone_sorted_media_metadata_report_job() -> None:
    """Refresh sorted metadata by processing each set in its own step pod."""

    coordination_token = _sorted_metadata_operation_lock()
    partial_reports = sorted_metadata_set_paths(coordination_token).map(
        sorted_metadata_extract_set
    )
    sorted_metadata_merge_sets(coordination_token, partial_reports.collect())


__all__ = [
    "standalone_sorted_media_metadata_report_job",
    "sorted_metadata_extract_set",
    "sorted_metadata_merge_sets",
    "sorted_metadata_set_paths",
]
