"""Optional Dagster definitions for map ingestion."""

from __future__ import annotations

from typing import Any

from map.ingestion.dagster_asset_payloads import (
    report_stage_output,
    sorted_metadata_report_output,
    sorted_registration_summary,
    unsorted_intake_report_output,
    unsorted_review_table_artifacts,
    validation_reports_metadata_summary,
    validation_reports_summary,
)
from map.ingestion.dagster_config import (
    MAP_CLUSTER_SMOKE_DEFAULTS,
    MAP_VALIDATION_REPORTS_DEFAULTS,
    SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
    SORTED_MEDIA_REGISTRATION_DEFAULTS,
    UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS,
    store_root_default,
)
from map.ingestion.dagster_run_config import (
    map_cluster_smoke_run_config,
    map_production_ingestion_run_config,
    map_validation_reports_run_config,
    sorted_media_metadata_run_config,
    unsorted_media_review_table_run_config,
    unsorted_review_intake_defaults,
)
from map.ingestion.dagster_previews import (
    map_validation_reports_preview,
    sorted_media_metadata_preview,
    sorted_media_registration_preview,
    unsorted_media_intake_preview,
)
from map.ingestion.dagster_pipeline_results import (
    cluster_smoke_preview,
    cluster_smoke_result,
)
from map.ingestion.dagster_review_actions import operator_review_actions

try:
    from dagster import (  # type: ignore[import-not-found]
        AssetSelection,
        Bool,
        DefaultScheduleStatus,
        Definitions,
        Int,
        MetadataValue,
        Output,
        RunRequest,
        String,
        asset,
        define_asset_job,
        schedule,
    )
except ImportError:  # pragma: no cover - exercised by callers when Dagster is absent.
    Definitions = None
    AssetSelection = None
    Bool = None
    DefaultScheduleStatus = None
    Int = None
    MetadataValue = None
    Output = None
    RunRequest = None
    String = None
    asset = None
    define_asset_job = None
    schedule = None


if asset is not None:
    from map.ingestion.dagster_production_assets import (
        PRODUCTION_PIPELINE_ASSETS,
    )
    from map.ingestion.dagster_schema import config_schema_from_defaults

    UNSORTED_REVIEW_INTAKE_DEFAULTS = unsorted_review_intake_defaults()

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
        config_schema=config_schema_from_defaults(
            SORTED_MEDIA_REGISTRATION_DEFAULTS,
            {
                "s3_uri": String,
                "endpoint_url": String,
                "max_sets": Int,
                "sample_limit": Int,
                "store_root": String,
                "store_kind": String,
            },
        ),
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
        config_schema=config_schema_from_defaults(
            SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
            {
                "s3_uri": String,
                "endpoint_url": String,
                "output_path": String,
                "max_sidecar_bytes": Int,
                "parse_sidecar_content": Bool,
                "record_extractor_outputs": Bool,
                "extractor_local_root": String,
                "max_extractor_output_bytes": Int,
            },
        ),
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
        config_schema=config_schema_from_defaults(
            UNSORTED_REVIEW_INTAKE_DEFAULTS,
            {
                "s3_uri": String,
                "endpoint_url": String,
                "output_path": String,
                "sorted_prefix": String,
                "sample_limit": Int,
                "max_sets": Int,
                "max_sidecar_bytes": Int,
                "parse_sidecar_content": Bool,
                "block_kml_dir": String,
                "parse_embedded_gps_content": Bool,
                "max_embedded_gps_files_per_set": Int,
                "max_embedded_gps_sets": Int,
                "max_embedded_gps_media_bytes": Int,
                "embedded_gps_max_points": Int,
                "record_extractor_outputs": Bool,
                "extractor_local_root": String,
                "max_extractor_output_bytes": Int,
            },
        ),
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
        config_schema=config_schema_from_defaults(
            UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS,
            {"output_base_path": String},
        ),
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
                "review_table_preview": MetadataValue.md(
                    str(review_table.get("preview") or "")
                ),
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

    operator_review_table_job = define_asset_job(
        name="operator_review_table_job",
        selection=AssetSelection.assets(
            operator_review_unsorted_intake,
            operator_review_table,
        ),
        config=unsorted_media_review_table_run_config(),
    )

    standalone_sorted_media_metadata_report_job = define_asset_job(
        name="standalone_sorted_media_metadata_report_job",
        selection=AssetSelection.assets(standalone_sorted_media_metadata_report),
    )

    standalone_validation_reports_job = define_asset_job(
        name="standalone_validation_reports_job",
        selection=AssetSelection.assets(
            operator_review_unsorted_intake,
            standalone_sorted_media_metadata_report,
            standalone_sorted_media_registration,
            operator_review_table,
            standalone_validation_reports_summary,
        ),
        config=map_validation_reports_run_config(),
    )
    operator_review_actions_job = define_asset_job(
        name="operator_review_actions_job",
        selection=AssetSelection.assets(operator_review_actions),
    )
    standalone_cluster_smoke_job = define_asset_job(
        name="standalone_cluster_smoke_job",
        selection=AssetSelection.assets(
            operator_review_unsorted_intake,
            standalone_sorted_media_registration,
            operator_review_table,
            standalone_cluster_smoke_summary,
        ),
        config=map_cluster_smoke_run_config(),
    )
    map_ingestion_production_pipeline_job = define_asset_job(
        name="map_ingestion_production_pipeline_job",
        selection=AssetSelection.assets(*PRODUCTION_PIPELINE_ASSETS),
        config=map_production_ingestion_run_config(),
    )

    @schedule(
        cron_schedule="0 4 * * *",
        job=operator_review_table_job,
        execution_timezone="UTC",
        default_status=DefaultScheduleStatus.RUNNING,
    )
    def operator_review_table_schedule(_context) -> RunRequest:
        """Refresh the full unsorted intake report and review table nightly."""

        return RunRequest(run_config=unsorted_media_review_table_run_config())

    @schedule(
        cron_schedule="0 3 * * *",
        job=standalone_sorted_media_metadata_report_job,
        execution_timezone="UTC",
        default_status=DefaultScheduleStatus.RUNNING,
    )
    def standalone_sorted_media_metadata_schedule(_context) -> RunRequest:
        """Refresh the full sorted-media metadata report nightly in the cluster."""

        return RunRequest(run_config=sorted_media_metadata_run_config())

    defs = Definitions(
        assets=[
            standalone_sorted_media_registration,
            standalone_sorted_media_metadata_report,
            operator_review_unsorted_intake,
            operator_review_table,
            standalone_validation_reports_summary,
            standalone_cluster_smoke_summary,
            *PRODUCTION_PIPELINE_ASSETS,
            operator_review_actions,
        ],
        jobs=[
            operator_review_table_job,
            operator_review_actions_job,
            standalone_sorted_media_metadata_report_job,
            standalone_validation_reports_job,
            standalone_cluster_smoke_job,
            map_ingestion_production_pipeline_job,
        ],
        schedules=[
            operator_review_table_schedule,
            standalone_sorted_media_metadata_schedule,
        ],
    )
else:
    defs = None


def load_definitions() -> Any:
    """Return Dagster definitions or raise a clear install error.

    Returns:
        Dagster definitions bundle for the map ingestion assets.

    Raises:
        RuntimeError: If Dagster is not installed in the current environment.
    """

    if defs is None:
        raise RuntimeError(
            "Dagster is not installed. Install requirements.txt to load definitions."
        )
    return defs
