"""Standalone Dagster asset declarations for map ingestion operators."""

from __future__ import annotations

from typing import Any

from dagster import MetadataValue, Output, asset  # type: ignore[import-not-found]

from map.ingestion.dagster_asset_payloads import (
    report_stage_output,
    sorted_metadata_report_output,
    sorted_registration_summary,
    unsorted_intake_report_output,
    unsorted_review_table_artifacts,
    validation_reports_metadata_summary,
    validation_reports_summary,
)
from map.ingestion.dagster_cluster_smoke import cluster_smoke_result
from map.ingestion.dagster_cluster_smoke_payloads import cluster_smoke_preview
from map.ingestion.dagster_config import (
    MAP_CLUSTER_SMOKE_DEFAULTS,
    MAP_VALIDATION_REPORTS_DEFAULTS,
    SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
    SORTED_MEDIA_REGISTRATION_DEFAULTS,
)
from map.ingestion.dagster_env import store_root_default
from map.ingestion.dagster_operator_schemas import (
    SORTED_MEDIA_METADATA_CONFIG_SCHEMA,
    SORTED_MEDIA_REGISTRATION_CONFIG_SCHEMA,
    UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA,
    UNSORTED_REVIEW_INTAKE_DEFAULTS,
    UNSORTED_REVIEW_TABLE_CONFIG_SCHEMA,
)
from map.ingestion.dagster_previews import (
    map_validation_reports_preview,
    sorted_media_metadata_preview,
    sorted_media_registration_preview,
    unsorted_media_intake_preview,
)


def _standalone_report_output(
    path: Any,
    report: dict[str, Any],
    preview_markdown: str,
) -> Any:
    """Return a Dagster output for a standalone file-backed report asset."""

    output = report_stage_output(path, report)
    return Output(
        output,
        metadata={
            "output_path": MetadataValue.path(str(output["output_path"])),
            "summary": MetadataValue.json(output["summary"]),
            "preview": MetadataValue.md(preview_markdown),
        },
    )


@asset(
    group_name="standalone_sorted_media",
    description=(
        "STANDALONE: register discovered sorted-media sets into a validation or "
        "selected catalog store."
    ),
    config_schema=SORTED_MEDIA_REGISTRATION_CONFIG_SCHEMA,
)
def standalone_sorted_media_registration(context) -> Any:
    """Batch-register discovered sorted S3 media sets."""

    config = {**SORTED_MEDIA_REGISTRATION_DEFAULTS, **dict(context.op_config)}
    summary = sorted_registration_summary(
        config,
        default_store_root=store_root_default(),
    )
    yield Output(
        summary,
        metadata={
            "summary": MetadataValue.json(
                {
                    "selected_set_count": summary["selected_set_count"],
                    "registered_count": summary["registered_count"],
                    "review_needed_count": summary["review_needed_count"],
                    "store_root": summary["store_root"],
                    "store_kind": summary["store_kind"],
                }
            ),
            "preview": MetadataValue.md(sorted_media_registration_preview(summary)),
        },
    )


@asset(
    group_name="standalone_sorted_media",
    description="STANDALONE: refresh the sorted-media file inventory report.",
    config_schema=SORTED_MEDIA_METADATA_CONFIG_SCHEMA,
)
def standalone_sorted_media_metadata_report(context) -> Any:
    """Write a fresh all-file sorted-media metadata report."""

    config = {**SORTED_MEDIA_METADATA_REPORT_DEFAULTS, **dict(context.op_config)}
    path, report = sorted_metadata_report_output(config)
    yield _standalone_report_output(
        path,
        report,
        sorted_media_metadata_preview(report),
    )


@asset(
    group_name="operator_review",
    description="STANDALONE: scan unsorted uploads for review and validation jobs.",
    config_schema=UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA,
)
def operator_review_unsorted_intake(context) -> Any:
    """Scan unsorted uploads and write sorting candidates."""

    config = {**UNSORTED_REVIEW_INTAKE_DEFAULTS, **dict(context.op_config)}
    path, report = unsorted_intake_report_output(config)
    yield _standalone_report_output(
        path,
        report,
        unsorted_media_intake_preview(report),
    )


@asset(
    group_name="operator_review",
    description="STANDALONE: convert the unsorted intake report into review tables.",
    config_schema=UNSORTED_REVIEW_TABLE_CONFIG_SCHEMA,
)
def operator_review_table(
    context,
    operator_review_unsorted_intake: dict[str, Any],
) -> Any:
    """Write compact operator-review artifacts for the unsorted intake report."""

    output_base_path = str(context.op_config["output_base_path"])
    artifacts = unsorted_review_table_artifacts(
        operator_review_unsorted_intake["output_path"],
        output_base_path,
    )
    yield Output(
        artifacts,
        metadata={
            "markdown_path": MetadataValue.path(artifacts["markdown_path"]),
            "csv_path": MetadataValue.path(artifacts["csv_path"]),
            "review_csv_path": MetadataValue.path(artifacts["review_csv_path"]),
            "json_path": MetadataValue.path(artifacts["json_path"]),
            "summary": MetadataValue.json(artifacts["summary"]),
            "preview": MetadataValue.md(artifacts["preview"]),
            "review_table": MetadataValue.md(artifacts["preview"]),
        },
    )


@asset(
    group_name="standalone_validation",
    description="STANDALONE: summarize validation reports without writes or publish.",
    deps=[
        operator_review_unsorted_intake,
        operator_review_table,
        standalone_sorted_media_metadata_report,
        standalone_sorted_media_registration,
    ],
)
def standalone_validation_reports_summary() -> Any:
    """Summarize the full operator-facing validation reports from report files."""

    summary = validation_reports_summary(MAP_VALIDATION_REPORTS_DEFAULTS)
    review_table = summary["unsorted_review_table"]
    yield Output(
        summary,
        metadata={
            "summary": MetadataValue.json(validation_reports_metadata_summary(summary)),
            "preview": MetadataValue.md(map_validation_reports_preview(summary)),
            "review_table_preview": MetadataValue.md(str(review_table.get("preview") or "")),
            "review_table_markdown_path": MetadataValue.path(
                str(review_table.get("markdown_path") or "")
            ),
        },
    )


@asset(
    group_name="standalone_smoke",
    description="STANDALONE: bounded non-destructive cluster smoke summary.",
    deps=[
        operator_review_unsorted_intake,
        operator_review_table,
        standalone_sorted_media_registration,
    ],
)
def standalone_cluster_smoke_summary() -> Any:
    """Summarize a bounded non-destructive in-cluster ingestion smoke run."""

    result = cluster_smoke_result(MAP_CLUSTER_SMOKE_DEFAULTS)
    summary = result["summary"]
    paths = result["paths"]
    yield Output(
        summary,
        metadata={
            "summary": MetadataValue.json(summary),
            "preview": MetadataValue.md(cluster_smoke_preview(summary)),
            "unsorted_report_path": MetadataValue.path(paths["unsorted_report_path"]),
            "review_table_path": MetadataValue.path(paths["review_table_path"]),
            "copy_report_path": MetadataValue.path(paths["copy_report_path"]),
            "sorted_catalog_root": MetadataValue.path(paths["sorted_catalog_root"]),
        },
    )


STANDALONE_DAGSTER_ASSETS = (
    standalone_sorted_media_registration,
    standalone_sorted_media_metadata_report,
    operator_review_unsorted_intake,
    operator_review_table,
    standalone_validation_reports_summary,
    standalone_cluster_smoke_summary,
)

__all__ = [
    "STANDALONE_DAGSTER_ASSETS",
    "operator_review_table",
    "operator_review_unsorted_intake",
    "standalone_cluster_smoke_summary",
    "standalone_sorted_media_metadata_report",
    "standalone_sorted_media_registration",
    "standalone_validation_reports_summary",
]
