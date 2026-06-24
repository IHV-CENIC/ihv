"""Parallel Dagster job for unsorted-media intake extraction."""

from __future__ import annotations

import hashlib
import re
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

from map.ingestion.dagster_asset_payloads import unsorted_intake_options
from map.ingestion.dagster_operator_schemas import (
    UNSORTED_REVIEW_TABLE_PARALLEL_CONFIG_SCHEMA,
    UNSORTED_REVIEW_TABLE_PARALLEL_DEFAULTS,
)
from map.ingestion.dagster_previews import unsorted_media_intake_preview
from map.ingestion.dagster_report_writers import (
    ArtifactLocation,
    join_artifact_uri,
    publish_local_artifacts_to_s3,
    read_json_reports,
    write_configured_report,
    write_json_report,
)
from map.ingestion.dagster_review_table_payloads import unsorted_review_table_artifacts
from map.ingestion.dagster_run_config import unsorted_media_review_table_run_config
from map.ingestion.unsorted_intake import (
    build_unsorted_media_intake_report_for_set,
    discover_unsorted_media_intake_sets,
    merge_unsorted_media_intake_reports,
)

try:
    from dagster_k8s import k8s_job_executor  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - local Dagster-only installs are optional.
    k8s_job_executor = multiprocess_executor


@op(
    config_schema=UNSORTED_REVIEW_TABLE_PARALLEL_CONFIG_SCHEMA,
    out=DynamicOut(str),
)
def unsorted_intake_set_paths(context) -> Any:
    """Emit one dynamic output for each unsorted-media set path."""

    config = _unsorted_review_config(context.op_config)
    set_paths = discover_unsorted_media_intake_sets(unsorted_intake_options(config))
    context.log.info("Discovered %s unsorted media sets", len(set_paths))
    for relative_set_path in set_paths:
        yield DynamicOutput(
            relative_set_path,
            mapping_key=_mapping_key(relative_set_path),
        )


@op(
    config_schema=UNSORTED_REVIEW_TABLE_PARALLEL_CONFIG_SCHEMA,
    out=Out(str),
)
def unsorted_intake_extract_set(context, relative_set_path: str) -> str:
    """Extract intake metadata for one unsorted-media set."""

    config = _unsorted_review_config(context.op_config)
    report = build_unsorted_media_intake_report_for_set(
        relative_set_path,
        unsorted_intake_options(config),
    )
    output_path = _partial_report_path(config, context.run_id, relative_set_path)
    write_json_report(output_path, report)
    context.log.info(
        "Wrote unsorted intake partial for %s to %s",
        relative_set_path,
        output_path,
    )
    return str(output_path)


@op(
    config_schema=UNSORTED_REVIEW_TABLE_PARALLEL_CONFIG_SCHEMA,
    out=Out(dict),
)
def unsorted_intake_merge_sets(context, partial_report_paths: list[str]) -> Any:
    """Merge per-set intake reports and write the review-table artifacts."""

    config = _unsorted_review_config(context.op_config)
    partial_reports = read_json_reports(sorted(partial_report_paths))
    report = merge_unsorted_media_intake_reports(
        partial_reports,
        unsorted_intake_options(config),
    )
    output_path, report = write_configured_report(config, "output_path", report)
    artifacts = unsorted_review_table_artifacts(
        str(output_path),
        str(config["output_base_path"]),
    )
    published_artifacts = publish_local_artifacts_to_s3(
        {
            "unsorted_intake": output_path,
            "review_table_markdown": artifacts["markdown_path"],
            "review_table_csv": artifacts["csv_path"],
            "review_table_decisions_csv": artifacts["review_csv_path"],
            "review_table_json": artifacts["json_path"],
        },
        config.get("final_report_root"),
    )
    intake_metadata = {
        "output_path": MetadataValue.path(str(output_path)),
        "partial_report_count": MetadataValue.int(len(partial_reports)),
        "summary": MetadataValue.json(dict(report.get("summary") or {})),
        "preview": MetadataValue.md(unsorted_media_intake_preview(report)),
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
            "unsorted_intake": {
                "output_path": str(output_path),
                "summary": report.get("summary") or {},
            },
            "unsorted_review_table": artifacts,
            "published_artifacts": published_artifacts,
        },
        metadata={
            **intake_metadata,
            "review_table_markdown_path": table_metadata["markdown_path"],
            "review_table_summary": table_metadata["summary"],
        },
    )


@job(
    executor_def=k8s_job_executor,
    config=unsorted_media_review_table_run_config(),
)
def operator_review_table_job() -> None:
    """Refresh unsorted intake by processing each set in its own step pod."""

    partial_reports = unsorted_intake_set_paths().map(unsorted_intake_extract_set)
    unsorted_intake_merge_sets(partial_reports.collect())


def _unsorted_review_config(op_config: dict[str, Any]) -> dict[str, Any]:
    """Return unsorted review config merged with environment-backed defaults."""

    return {**UNSORTED_REVIEW_TABLE_PARALLEL_DEFAULTS, **dict(op_config)}


def _partial_report_path(
    config: dict[str, Any],
    run_id: str,
    relative_set_path: str,
) -> ArtifactLocation:
    """Return the artifact path for one per-set partial report."""

    return join_artifact_uri(
        str(config["partial_output_root"]),
        run_id,
        f"{_mapping_key(relative_set_path)}.json",
    )


def _mapping_key(relative_set_path: str) -> str:
    """Return a stable Dagster dynamic mapping key for an unsorted set path."""

    slug = re.sub(r"[^A-Za-z0-9_]+", "_", relative_set_path.strip("/")).strip("_")
    digest = hashlib.sha1(relative_set_path.encode("utf-8")).hexdigest()[:10]
    return f"set_{slug[:80]}_{digest}"


__all__ = [
    "operator_review_table_job",
    "unsorted_intake_extract_set",
    "unsorted_intake_merge_sets",
    "unsorted_intake_set_paths",
]
