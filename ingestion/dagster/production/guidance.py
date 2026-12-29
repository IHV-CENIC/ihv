"""Render production-stage and standalone-job Dagster guidance for map ingestion.

The constants and helpers in this module define the canonical production
pipeline stage list, standalone operator surfaces, and Markdown previews shown
in Dagster materialization metadata. They return plain dictionaries and strings
so tests and non-Dagster tooling can verify the operator guidance directly. The
canonical stage sequence remains a private dependency of the guidance renderers.
"""

from __future__ import annotations

from typing import Any, Mapping

from common.io.json_helpers import mapping_or_empty as _mapping
from ingestion.dagster.production.sequence import (
    PRODUCTION_PIPELINE_STAGES as _PRODUCTION_PIPELINE_STAGES,
)
from ingestion.dagster.production.sequence import (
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
        "purpose": "Plan one M3M direct-ODM product set, then register verified COGs.",
        "when": "Plan or register one reviewed sorted M3M RGB or multispectral set.",
        "writes": "ODM/COG plan and verified STAC registration reports.",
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
    {
        "group": "orthophoto_review",
        "job": "map_orthophoto_visual_review_job",
        "label": "Record visual reviews",
        "purpose": "Record our approval or rejection of published orthophotos.",
        "when": "Launch after we look at maps. Approved maps can be review references.",
        "writes": "One visual review JSON beside the COG of each map.",
    },
    {
        "group": "direct_odm_batch",
        "job": "map_direct_odm_rerun_job",
        "label": "Rerun published direct ODM sets",
        "purpose": "Add a rerun entry for each request beside the published map of its set.",
        "when": "Launch with one request for each set to rerun. The batch tick runs them.",
        "writes": "Rerun entries in the approval manifest, and one audit for each.",
    },
    {
        "group": "direct_odm_batch",
        "job": "map_direct_odm_retry_job",
        "label": "Retry a failed direct ODM entry",
        "purpose": "Retry the failed stage in its kept workspace, with recipe choices.",
        "when": "Launch after we review a failure, such as a heading check stop.",
        "writes": "The entry, its retry history, a retry Job, and an audit.",
    },
    {
        "group": "direct_odm_batch",
        "job": "map_direct_odm_promote_job",
        "label": "Promote a reviewed rerun",
        "purpose": "List a reviewed rerun map and archive the STAC items it replaces.",
        "when": "Launch after we review a rerun that the batch tick held.",
        "writes": "Catalog listings, archive STAC items, the entry promotion, and an audit.",
    },
    {
        "group": "direct_odm_batch",
        "job": "map_direct_odm_requeue_publication_job",
        "label": "Requeue failed publications",
        "purpose": "Send entries that the coverage review failed back to registration.",
        "when": "Launch after a change to the review, for entries with finished COGs.",
        "writes": "The entry state and requeue record, and one audit for each entry.",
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
            "`map_ingestion_production_pipeline_job` materializes these eight "
            "production assets in order:"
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

    summary = _mapping(result.get("summary"))
    paths = _mapping(result.get("paths"))
    registration = _mapping(summary.get("stac_registration"))
    publish = _mapping(summary.get("publish"))
    derivatives = _mapping(summary.get("derivative_generation"))
    storage = _mapping(summary.get("storage_locations"))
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
    "production_ingestion_preview",
    "production_pipeline_sequence_markdown",
    "production_stage_preview",
]
