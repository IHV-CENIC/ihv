"""Render operator-facing Dagster guidance for map ingestion.

The constants and helpers in this module define the canonical production
pipeline stage list, standalone operator surfaces, and Markdown previews shown
in Dagster materialization metadata. They return plain dictionaries and strings
so tests and non-Dagster tooling can verify the operator guidance directly. The
canonical stage sequence remains a private dependency of the guidance renderers.
"""

from __future__ import annotations

from typing import Any, Mapping

from map.ingestion.dagster_production_sequence import (
    PRODUCTION_PIPELINE_STAGES as _PRODUCTION_PIPELINE_STAGES,
    production_pipeline_sequence as _production_pipeline_sequence,
    production_pipeline_stage as _production_pipeline_stage,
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
    {
        "group": "sorted_odm_pipeline",
        "job": "map_sorted_odm_pipeline_job",
        "label": "Selected sorted ODM set",
        "purpose": "Plan or explicitly submit one M3M ODM task, then register verified COGs.",
        "when": "Process one reviewed sorted M3M RGB or multispectral set.",
        "writes": "ODM/COG/STAC reports; ScaleODM submission requires an explicit apply flag.",
    },
    {
        "group": "sorted_extractor",
        "job": "map_sorted_extractor_job",
        "label": "Selected sorted extractor",
        "purpose": "Run bounded external metadata extraction for one source-only sorted set.",
        "when": "Extract full media only after selecting the set and enabling the apply flag.",
        "writes": "One extraction report; temporary S3 downloads are removed after each file.",
    },
    {
        "group": "direct_odm_batch",
        "job": "map_direct_odm_batch_job",
        "label": "Approved direct ODM backlog",
        "purpose": (
            "Advance the explicitly approved M3M still-image backlog through direct ODM."
        ),
        "when": "Launch once to persist approval and submit all approved still-image Jobs.",
        "writes": "Approval, per-set plan/registration, and COG/STAC evidence reports.",
    },
)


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
    for stage in _PRODUCTION_PIPELINE_STAGES:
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
        "production_pipeline": _production_pipeline_sequence(),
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

    stage = _production_pipeline_stage(asset_name)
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


__all__ = [
    "STANDALONE_DAGSTER_SURFACES",
    "operator_guide_markdown",
    "operator_guide_payload",
    "production_ingestion_preview",
    "production_pipeline_sequence_markdown",
    "production_stage_preview",
]
