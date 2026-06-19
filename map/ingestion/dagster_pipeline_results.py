"""Build Dagster cluster-smoke and production-result payloads for map ingestion.

This module contains the pure result-shaping layer used by Dagster assets and
tests. It coordinates report-stage helpers, summarizes file-backed artifacts,
and renders compact previews without importing Dagster runtime types.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Mapping

from map.ingestion.dagster_asset_payloads import (
    report_stage_output,
)
from map.ingestion.dagster_production_payloads import (
    asset_organization_report_output,
    derivative_generation_report_output,
    publish_report_output,
    spatial_classification_report_output,
    stac_registration_report_output,
    storage_location_report_output,
)
from map.ingestion.dagster_guidance import production_pipeline_sequence
from map.ingestion.dagster_outputs import (
    json_report_output,
    review_table_output,
    sorted_registration_output,
)
from map.ingestion.review_actions import (
    ReviewActionWorkflowRequest,
    write_review_action_workflow,
)


def cluster_smoke_result(defaults: Mapping[str, Any]) -> dict[str, Any]:
    """Run and summarize the bounded non-destructive cluster-smoke workflow.

    The smoke workflow selects ready sorting candidates from an intake report,
    writes review-action artifacts in dry-run mode, and summarizes existing
    sorted-registration and review-table outputs. It does not execute copy or
    tagging operations.

    Args:
        defaults: Cluster-smoke defaults containing report paths, output paths,
            approval limits, copy-operation limits, and the validation catalog
            root.

    Returns:
        JSON-serializable payload with ``summary`` counts and ``paths`` for
        generated or inspected artifacts.

    Raises:
        OSError: If required report or artifact files cannot be read or written.
        json.JSONDecodeError: If a referenced JSON report is malformed.
    """

    ready_set_ids = ready_sorting_candidate_ids(
        str(defaults["unsorted_intake_output_path"]),
        int(defaults["approval_ready_set_limit"]),
    )
    review_actions = write_review_action_workflow(
        ReviewActionWorkflowRequest(
            str(defaults["unsorted_intake_output_path"]),
            str(defaults["approval_output_path"]),
            str(defaults["rollback_output_path"]),
            str(defaults["copy_report_output_path"]),
            rollback_report_output_path=str(defaults["rollback_report_output_path"]),
            approve_set_ids=ready_set_ids,
            reviewed_by="cluster-smoke",
            trigger_copy_tagging=True,
            execute_copy_tagging=False,
            max_copy_operations=int(defaults["max_copy_operations"]),
            endpoint_url=os.environ.get("S3_ENDPOINT_URL") or None,
            aws_cli=os.environ.get("MAP_AWS_CLI") or None,
        )
    )
    sorted_registration = sorted_registration_output(
        str(defaults["sorted_validation_store_root"])
    )
    review_table = review_table_output(str(defaults["unsorted_review_table_output_base"]))
    summary = {
        "unsorted_intake": json_report_output(
            str(defaults["unsorted_intake_output_path"])
        ).get("summary", {}),
        "unsorted_review_table": review_table.get("summary", {}),
        "sorted_registration": {
            "store_root": sorted_registration.get("store_root"),
            "registered_count": sorted_registration.get("registered_count", 0),
            "review_needed_count": sorted_registration.get("review_needed_count", 0),
        },
        "review_actions": review_actions["summary"],
        "copy_report": review_actions["copy_report_summary"],
        "approved_set_ids": ready_set_ids,
    }
    return {
        "summary": summary,
        "paths": {
            "unsorted_report_path": str(defaults["unsorted_intake_output_path"]),
            "review_table_path": str(review_table.get("json_path") or ""),
            "copy_report_path": review_actions["copy_report_output"],
            "sorted_catalog_root": str(defaults["sorted_validation_store_root"]),
        },
    }


def production_ingestion_result(
    config: Mapping[str, Any],
    *,
    intake_report_path: str,
) -> dict[str, Any]:
    """Run the report-driven production ingestion workflow from one intake report.

    This helper executes the production report stages in order: spatial
    classification, asset organization, derivative planning, storage-location
    reporting, STAC registration, and publish-decision reporting. Each stage
    writes its configured report before the final summary is assembled.

    Args:
        config: Production ingestion config containing stage output paths,
            catalog-store settings, source boundaries, sorted prefixes, and
            publish settings.
        intake_report_path: Path to the upstream unsorted-intake report.

    Returns:
        JSON-serializable production summary with stage summaries, pipeline
        sequence, catalog mode, and report paths.

    Raises:
        OSError: If any stage report cannot be read or written.
        json.JSONDecodeError: If an upstream JSON report is malformed.
        Exception: Propagates catalog-store and report-builder failures from
            the individual stage helpers.
    """

    spatial_path, spatial_report = spatial_classification_report_output(
        config,
        intake_report_path=intake_report_path,
    )
    organized_path, organization_report = asset_organization_report_output(
        config,
        spatial_report_path=str(spatial_path),
    )
    derivatives_path, derivative_report = derivative_generation_report_output(
        config,
        organized_report_path=str(organized_path),
    )
    storage_path, storage_report = storage_location_report_output(
        config,
        derivative_report_path=str(derivatives_path),
    )
    registration_path, registration_report = stac_registration_report_output(
        config,
        derivative_report_path=str(derivatives_path),
    )
    publish_path, publish_report = publish_report_output(
        config,
        registration_report=registration_report,
    )

    return production_ingestion_result_from_stage_outputs(
        config,
        intake_report_path=intake_report_path,
        spatial_output=report_stage_output(spatial_path, spatial_report),
        organization_output=report_stage_output(organized_path, organization_report),
        derivative_output=report_stage_output(derivatives_path, derivative_report),
        storage_output=report_stage_output(storage_path, storage_report),
        registration_output=report_stage_output(registration_path, registration_report),
        publish_output=report_stage_output(publish_path, publish_report),
    )


def production_ingestion_result_from_stage_outputs(
    config: Mapping[str, Any],
    *,
    intake_report_path: str,
    spatial_output: Mapping[str, Any],
    organization_output: Mapping[str, Any],
    derivative_output: Mapping[str, Any],
    storage_output: Mapping[str, Any],
    registration_output: Mapping[str, Any],
    publish_output: Mapping[str, Any],
) -> dict[str, Any]:
    """Build the final production summary from explicit Dagster stage outputs.

    Dagster assets call this variant when each stage has already materialized
    independently. The function trusts the supplied stage payloads and only
    extracts their summaries and output paths.

    Args:
        config: Minimal production config containing ``store_kind`` and
            ``catalog_only`` values for the final summary.
        intake_report_path: Path to the original unsorted-intake report.
        spatial_output: Spatial-classification stage output payload.
        organization_output: Asset-organization stage output payload.
        derivative_output: Derivative-planning stage output payload.
        storage_output: Storage-location stage output payload.
        registration_output: STAC-registration stage output payload.
        publish_output: Publish-decision stage output payload.

    Returns:
        JSON-serializable production summary with stage summaries and report
        paths.

    Examples:
        >>> result = production_ingestion_result_from_stage_outputs(
        ...     {"store_kind": "local", "catalog_only": True},
        ...     intake_report_path="tmp/intake.json",
        ...     spatial_output={"output_path": "tmp/spatial.json", "summary": {}},
        ...     organization_output={"output_path": "tmp/organized.json", "summary": {}},
        ...     derivative_output={"output_path": "tmp/derivatives.json", "summary": {}},
        ...     storage_output={"output_path": "tmp/storage.json", "summary": {}},
        ...     registration_output={"output_path": "tmp/registered.json", "summary": {}},
        ...     publish_output={"output_path": "tmp/publish.json", "summary": {}},
        ... )
        >>> result["summary"]["catalog_only"]
        True
    """

    spatial_summary = dict(spatial_output.get("summary") or {})
    organization_summary = dict(organization_output.get("summary") or {})
    derivative_summary = dict(derivative_output.get("summary") or {})
    return {
        "summary": {
            "asset_organization": dict(organization_summary.get("asset_organization") or {}),
            "store_kind": str(config.get("store_kind") or "local"),
            "catalog_only": bool(config.get("catalog_only")),
            "derivative_generation": dict(
                derivative_summary.get("derivative_generation") or {}
            ),
            "pipeline_sequence": production_pipeline_sequence(),
            "publish": dict(publish_output.get("summary") or {}),
            "spatial_classification": dict(
                spatial_summary.get("spatial_classification") or {}
            ),
            "stac_registration": dict(registration_output.get("summary") or {}),
            "storage_locations": dict(storage_output.get("summary") or {}),
        },
        "paths": {
            "intake_report_path": intake_report_path,
            "spatial_report_path": str(spatial_output.get("output_path") or ""),
            "asset_organization_report_path": str(
                organization_output.get("output_path") or ""
            ),
            "derivative_report_path": str(derivative_output.get("output_path") or ""),
            "storage_location_report_path": str(storage_output.get("output_path") or ""),
            "stac_registration_report_path": str(registration_output.get("output_path") or ""),
            "publish_report_path": str(publish_output.get("output_path") or ""),
        },
    }


def ready_sorting_candidate_ids(report_path: str, limit: int) -> list[str]:
    """Return ready sorting-candidate set IDs from a generated intake report.

    Args:
        report_path: Path to an unsorted-intake JSON report.
        limit: Maximum number of ready set IDs to return. A non-positive value
            disables selection.

    Returns:
        Ready sorting-candidate set IDs in report order, capped by ``limit``.
        Missing reports or non-positive limits return an empty list.

    Raises:
        OSError: If the report exists but cannot be read.
        json.JSONDecodeError: If the report file is not valid JSON.
    """

    path = Path(report_path)
    if limit <= 0 or not path.exists():
        return []
    report = json.loads(path.read_text(encoding="utf-8"))
    return [
        set_id
        for item in report.get("sets", [])
        for set_id in [str(item.get("set_id") or "").strip()]
        if set_id and (item.get("sorting_candidate") or {}).get("status") == "ready"
    ][:limit]


def cluster_smoke_preview(summary: Mapping[str, Any]) -> str:
    """Render a compact Markdown preview for the cluster-smoke validation job.

    Args:
        summary: Cluster-smoke summary payload containing optional approved-set,
            sorted-registration, review-action, and copy-report counts.

    Returns:
        Markdown text suitable for Dagster materialization preview metadata.
    """

    registration = dict(summary.get("sorted_registration") or {})
    review_actions = dict(summary.get("review_actions") or {})
    copy_report = dict(summary.get("copy_report") or {})
    return "\n".join(
        [
            "# Map ingestion cluster smoke",
            "",
            f"Approved smoke sets: {len(summary.get('approved_set_ids') or [])}",
            f"Registered sorted sets: {registration.get('registered_count', 0)}",
            f"Review-needed sorted sets: {registration.get('review_needed_count', 0)}",
            f"Ready candidates: {review_actions.get('ready_candidate_count', 0)}",
            f"Dry-run copy operations: {copy_report.get('dry_run_operation_count', 0)}",
            f"Failed copy operations: {copy_report.get('failed_operation_count', 0)}",
        ]
    )
