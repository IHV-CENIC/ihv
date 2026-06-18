"""Render operator-facing Dagster guidance for map ingestion.

The constants and helpers in this module define the canonical production
pipeline stage list, standalone operator surfaces, and Markdown previews shown
in Dagster materialization metadata. They return plain dictionaries and strings
so tests and non-Dagster tooling can verify the operator guidance directly.
"""

from __future__ import annotations

from typing import Any, Mapping

PRODUCTION_PIPELINE_STAGES: tuple[dict[str, str], ...] = (
    {
        "asset": "map_ingestion_00_start_here",
        "kind": "guide",
        "label": "Start here",
        "output": "Dagster guide materialization",
        "purpose": "Choose the production job or a standalone operator tool.",
        "stage": "0",
    },
    {
        "asset": "map_ingestion_01_unsorted_intake",
        "kind": "pipeline",
        "label": "Unsorted intake",
        "output": "production-unsorted-intake.json",
        "purpose": "Scan unsorted uploads and build sorting candidates.",
        "stage": "1",
    },
    {
        "asset": "map_ingestion_02_spatial_classification",
        "kind": "pipeline",
        "label": "Spatial classification",
        "output": "production-unsorted-spatial.json",
        "purpose": "Assign blocks, routes, and spatial records from capture geometry.",
        "stage": "2",
    },
    {
        "asset": "map_ingestion_03_asset_organization",
        "kind": "pipeline",
        "label": "Asset organization",
        "output": "production-unsorted-organized.json",
        "purpose": "Rewrite ready candidates to the canonical sorted S3 layout.",
        "stage": "3",
    },
    {
        "asset": "map_ingestion_04_derivative_planning",
        "kind": "pipeline",
        "label": "Derivative planning",
        "output": "production-unsorted-derivatives.json",
        "purpose": "Plan COGs, thumbnails, proxies, panoramas, and ODM outputs.",
        "stage": "4",
    },
    {
        "asset": "map_ingestion_05_storage_locations",
        "kind": "pipeline",
        "label": "Storage locations",
        "output": "production-storage-locations.json",
        "purpose": "Report raw, sorted-copy, and processed-output storage paths.",
        "stage": "5",
    },
    {
        "asset": "map_ingestion_06_stac_registration",
        "kind": "pipeline",
        "label": "STAC registration",
        "output": "production-stac-registration.json",
        "purpose": "Register ready report sets into the selected catalog store.",
        "stage": "6",
    },
    {
        "asset": "map_ingestion_07_publish_decision",
        "kind": "pipeline",
        "label": "Publish decision",
        "output": "production-publish-report.json",
        "purpose": "Publish registered datasets or record catalog-only audit decisions.",
        "stage": "7",
    },
    {
        "asset": "map_ingestion_08_pipeline_summary",
        "kind": "pipeline",
        "label": "Pipeline summary",
        "output": "Dagster summary materialization",
        "purpose": "Summarize all production stage outputs and report paths.",
        "stage": "8",
    },
)

STANDALONE_DAGSTER_SURFACES: tuple[dict[str, str], ...] = (
    {
        "group": "standalone_validation",
        "job": "standalone_validation_reports_job",
        "label": "Validation reports",
        "purpose": "Operator validation reports only; no copy/tagging or live publish.",
        "when": "Refresh the current sorted and unsorted health report.",
        "writes": "Report files and the report-local validation catalog.",
    },
    {
        "group": "operator_review",
        "job": "operator_review_table_job",
        "label": "Review queue",
        "purpose": "Refresh unsorted review artifacts for human decisions.",
        "when": "Update the operator review queue before making decisions.",
        "writes": "Markdown, CSV, JSON, and editable decision artifacts.",
    },
    {
        "group": "operator_review",
        "job": "operator_review_actions_job",
        "label": "Review actions",
        "purpose": "Apply review decisions and optional guarded copy/tagging.",
        "when": "Apply approved/rejected decisions from the review table.",
        "writes": "Decision reports; S3 writes only when execution flags are enabled.",
    },
    {
        "group": "standalone_smoke",
        "job": "standalone_cluster_smoke_job",
        "label": "Cluster smoke",
        "purpose": "Bounded non-destructive smoke path for the cluster runtime.",
        "when": "Check that the in-cluster runtime can execute the workflow.",
        "writes": "Smoke reports, local smoke catalog, and copy/tagging dry-run output.",
    },
    {
        "group": "standalone_sorted_media",
        "job": "standalone_sorted_media_metadata_report_job",
        "label": "Sorted inventory",
        "purpose": "Standalone sorted-media file inventory.",
        "when": "Refresh only the existing sorted-media file inventory.",
        "writes": "Sorted-media metadata report only.",
    },
)


def production_pipeline_sequence() -> list[dict[str, str]]:
    """Return the ordered production Dagster pipeline stage descriptions.

    Returns:
        Copies of the configured production stage dictionaries in execution
        order, including the start-here guide stage and final summary stage.
    """

    return [dict(stage) for stage in PRODUCTION_PIPELINE_STAGES]


def production_pipeline_stage(asset_name: str) -> dict[str, str]:
    """Return the configured production pipeline stage for a Dagster asset.

    Args:
        asset_name: Dagster asset name to locate in the production sequence.

    Returns:
        A copy of the matching production stage dictionary.

    Raises:
        KeyError: If ``asset_name`` is not a known production pipeline asset.
    """

    for stage in PRODUCTION_PIPELINE_STAGES:
        if stage["asset"] == asset_name:
            return dict(stage)
    raise KeyError(f"Unknown production pipeline asset: {asset_name}")


def production_pipeline_sequence_markdown() -> str:
    """Render the production pipeline and standalone Dagster surfaces.

    Returns:
        Markdown table text describing the ordered production stages and the
        standalone operator jobs that are intentionally separate from that
        pipeline.
    """

    lines = [
        "# Map ingestion production sequence",
        "",
        (
            "`map_ingestion_production_pipeline_job` materializes the start-here guide "
            "and these assets in order:"
        ),
        "",
        "| Stage | Asset | Purpose | Output |",
        "| --- | --- | --- | --- |",
    ]
    for stage in PRODUCTION_PIPELINE_STAGES:
        lines.append("| {stage} | `{asset}` | {purpose} | `{output}` |".format(**stage))
    lines.extend(
        [
            "",
            "Standalone operator jobs are separate from the production pipeline:",
            "",
            "| Job | Asset group | When to use | Writes |",
            "| --- | --- | --- | --- |",
        ]
    )
    for item in STANDALONE_DAGSTER_SURFACES:
        lines.append("| `{job}` | `{group}` | {when} | {writes} |".format(**item))
    return "\n".join(lines)


def operator_guide_payload() -> dict[str, Any]:
    """Return the lightweight operator guide payload for the start-here asset.

    Returns:
        JSON-serializable payload with production pipeline stages and standalone
        Dagster job descriptions.
    """

    return {
        "production_pipeline": production_pipeline_sequence(),
        "standalone_jobs": [dict(item) for item in STANDALONE_DAGSTER_SURFACES],
    }


def operator_guide_markdown() -> str:
    """Render a start-here guide for the Dagster asset list.

    Returns:
        Markdown text that helps operators choose between the production
        pipeline job and standalone validation, review, smoke, or inventory
        jobs.
    """

    job_choices = [
        "| Production publish path | `map_ingestion_production_pipeline_job` | "
        "`production_pipeline` | Ordered stage outputs and catalog-only publish by default. |",
    ]
    job_choices.extend(
        "| {label} | `{job}` | `{group}` | {writes} |".format(**item)
        for item in STANDALONE_DAGSTER_SURFACES
    )
    lines = [
        "# Start here: map ingestion",
        "",
        "Choose one job; production assets and standalone tools are intentionally separate.",
        "",
        "| Goal | Run this Dagster job | Asset group | Writes |",
        "| --- | --- | --- | --- |",
        *job_choices,
        "",
        production_pipeline_sequence_markdown(),
    ]
    return "\n".join(lines)


def production_stage_preview(
    asset_name: str,
    output: Mapping[str, Any],
) -> str:
    """Render a compact preview for one production pipeline stage.

    Args:
        asset_name: Production Dagster asset name whose stage metadata should be
            rendered.
        output: Stage output payload containing an optional ``output_path``.

    Returns:
        Markdown preview text for Dagster materialization metadata.

    Raises:
        KeyError: If ``asset_name`` is not a known production pipeline asset.
    """

    stage = production_pipeline_stage(asset_name)
    return "\n".join(
        [
            f"# Stage {stage['stage']}: {stage['label']}",
            "",
            stage["purpose"],
            "",
            f"Output: {output.get('output_path', 'unknown')}",
            "",
            production_pipeline_sequence_markdown(),
        ]
    )


def production_ingestion_preview(result: Mapping[str, Any]) -> str:
    """Render a compact preview for the production ingestion report workflow.

    Args:
        result: Production ingestion result containing ``summary`` and ``paths``
            payloads from the final pipeline summary asset.

    Returns:
        Markdown preview text with the production sequence, catalog mode,
        high-level report counts, and key report paths.
    """

    summary = dict(result.get("summary") or {})
    paths = dict(result.get("paths") or {})
    registration = dict(summary.get("stac_registration") or {})
    publish = dict(summary.get("publish") or {})
    derivatives = dict(summary.get("derivative_generation") or {})
    storage = dict(summary.get("storage_locations") or {})
    return "\n".join(
        [
            "# Map production ingestion reports",
            "",
            "This materialization summarizes the ordered production pipeline.",
            "",
            production_pipeline_sequence_markdown(),
            "",
            f"Store kind: {summary.get('store_kind', 'local')}",
            f"Catalog-only mode: {summary.get('catalog_only', True)}",
            f"Registered datasets: {registration.get('registered_dataset_count', 0)}",
            f"Skipped registration sets: {registration.get('skipped_set_count', 0)}",
            f"Derivative jobs: {derivatives.get('planned_job_count', 0)}",
            f"Located raw files: {storage.get('raw_file_count', 0)}",
            f"Located processed outputs: {storage.get('processed_location_count', 0)}",
            f"Published datasets: {publish.get('published_dataset_count', 0)}",
            f"Catalog-only datasets: {publish.get('catalog_only_dataset_count', 0)}",
            "",
            f"Intake report: {paths.get('intake_report_path', 'unknown')}",
            f"Publish report: {paths.get('publish_report_path', 'unknown')}",
        ]
    )
