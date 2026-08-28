"""Parallel Dagster job for sorted-media metadata extraction.

The module exposes only its job and op declarations; report, configuration, preview, and
metadata helpers remain private dependencies of those declarations.
"""

from __future__ import annotations

from typing import Any

from dagster import (  # type: ignore[import-not-found]
    AssetMaterialization,
    DynamicOut,
    DynamicOutput,
    MetadataValue,
    Out,
    Output,
    job,
    multiprocess_executor,
    op,
)

from map.ingestion.dagster_asset_payloads import (
    sorted_metadata_options as _sorted_metadata_options,
)
from map.ingestion.dagster_sorted_media_defaults import (
    SORTED_MEDIA_METADATA_REPORT_DEFAULTS as _SORTED_METADATA_DEFAULTS,
)
from map.ingestion.dagster_operator_schemas import (
    SORTED_MEDIA_METADATA_CONFIG_SCHEMA as _SORTED_METADATA_SCHEMA,
)
from map.ingestion.dagster_media_report_previews import (
    sorted_media_metadata_preview as _sorted_media_metadata_preview,
)
from map.ingestion.dagster_artifact_io import (
    read_json_reports as _read_json_reports,
    write_json_report as _write_json_report,
)
from map.ingestion.dagster_artifact_s3 import (
    publish_local_artifacts_to_s3 as _publish_local_artifacts_to_s3,
)
from map.ingestion.dagster_report_writers import (
    partial_report_artifact_path as _partial_report_artifact_path,
    set_mapping_key as _set_mapping_key,
    write_configured_report as _write_configured_report,
)
from map.ingestion.dagster_run_config import (
    sorted_media_metadata_run_config as _sorted_media_metadata_run_config,
)
from map.ingestion.dagster_report_coordination import (
    acquire_report_operation_lock as _acquire_report_operation_lock,
    release_report_operation_lock as _release_report_operation_lock,
)
from map.ingestion.sorted_metadata_report_fanout import (
    build_sorted_media_metadata_report_for_set as _build_sorted_metadata_report_for_set,
    discover_sorted_media_metadata_sets as _discover_sorted_metadata_sets,
    merge_sorted_media_metadata_reports as _merge_sorted_metadata_reports,
)
from map.ingestion.sorted_media_tag_mismatches import (
    write_sorted_media_tag_mismatch_reports as _write_sorted_media_tag_mismatch_reports,
)
from map.ingestion.sorted_media_set_relations import (
    write_sorted_media_set_relation_reports as _write_sorted_media_set_relation_reports,
)

try:
    from map.ingestion.dagster_k8s_executor import (
        k8s_job_executor as _k8s_job_executor,
    )
except ImportError:  # pragma: no cover - local Dagster-only installs are optional.
    _k8s_job_executor = multiprocess_executor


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

    del coordination_token
    config = _sorted_metadata_config(context.op_config)
    set_paths = _discover_sorted_metadata_sets(_sorted_metadata_options(config))
    context.log.info("Discovered %s sorted media sets", len(set_paths))
    for relative_set_path in set_paths:
        yield DynamicOutput(
            relative_set_path,
            mapping_key=_set_mapping_key(relative_set_path),
        )


@op(
    config_schema=_SORTED_METADATA_SCHEMA,
    out=Out(str),
)
def sorted_metadata_extract_set(context, relative_set_path: str) -> str:
    """Extract metadata for one sorted-media set and write a partial report."""

    config = _sorted_metadata_config(context.op_config)
    report = _build_sorted_metadata_report_for_set(
        relative_set_path,
        _sorted_metadata_options(config),
    )
    output_path = _partial_report_artifact_path(
        config["partial_output_root"],
        context.run_id,
        relative_set_path,
    )
    _write_json_report(output_path, report)
    context.log.info(
        "Wrote sorted metadata partial for %s to %s",
        relative_set_path,
        output_path,
    )
    return str(output_path)


@op(
    config_schema=_SORTED_METADATA_SCHEMA,
    out=Out(dict),
)
def sorted_metadata_merge_sets(
    context,
    coordination_token: str,
    partial_report_paths: list[str],
) -> Any:
    """Merge per-set partial reports and write the standard sorted metadata report."""

    try:
        config = _sorted_metadata_config(context.op_config)
        partial_reports = _read_json_reports(sorted(partial_report_paths))
        report = _merge_sorted_metadata_reports(
            partial_reports,
            _sorted_metadata_options(config),
        )
        output_path, report = _write_configured_report(config, "output_path", report)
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
        summary = dict(report.get("summary") or {})
        materialization_metadata = {
            "output_path": MetadataValue.path(str(output_path)),
            "partial_report_count": MetadataValue.int(len(partial_reports)),
            "summary": MetadataValue.json(summary),
            "tag_mismatch_json_path": MetadataValue.path(str(tag_mismatch_paths["json"])),
            "tag_mismatch_csv_path": MetadataValue.path(str(tag_mismatch_paths["csv"])),
            "tag_mismatch_markdown_path": MetadataValue.path(str(tag_mismatch_paths["md"])),
            "tag_mismatch_count": MetadataValue.int(
                int(tag_mismatch_report.get("review_needed_set_count") or 0)
            ),
            "set_relations_json_path": MetadataValue.path(str(set_relation_paths["json"])),
            "set_relations_csv_path": MetadataValue.path(str(set_relation_paths["csv"])),
            "set_relations_markdown_path": MetadataValue.path(str(set_relation_paths["md"])),
            "preview": MetadataValue.md(_sorted_media_metadata_preview(report)),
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


def _sorted_metadata_config(op_config: dict[str, Any]) -> dict[str, Any]:
    """Return sorted metadata config merged with environment-backed defaults."""

    return {**_SORTED_METADATA_DEFAULTS, **dict(op_config)}


__all__ = [
    "standalone_sorted_media_metadata_report_job",
    "sorted_metadata_extract_set",
    "sorted_metadata_merge_sets",
    "sorted_metadata_set_paths",
]
