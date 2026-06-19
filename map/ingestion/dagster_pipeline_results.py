"""Build Dagster production-result payloads for map ingestion.

This module contains the pure production result-shaping layer used by Dagster
assets and tests. It coordinates report-stage helpers and summarizes
file-backed artifacts without importing Dagster runtime types.
"""

from __future__ import annotations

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
from map.ingestion.dagster_production_sequence import production_pipeline_sequence

PRODUCTION_STAGE_REPORT_PATHS: tuple[tuple[str, str], ...] = (
    ("spatial_report_path", "spatial"),
    ("asset_organization_report_path", "organization"),
    ("derivative_report_path", "derivative"),
    ("storage_location_report_path", "storage"),
    ("stac_registration_report_path", "registration"),
    ("publish_report_path", "publish"),
)

PRODUCTION_STAGE_REPORT_PATH_KEYS: tuple[str, ...] = tuple(
    path_key for path_key, _stage_key in PRODUCTION_STAGE_REPORT_PATHS
)


def _stage_output_path(stage_output: Mapping[str, Any]) -> str:
    """Return the string path emitted by a production stage output."""

    return str(stage_output.get("output_path") or "")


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
    stage_outputs = {
        "spatial": spatial_output,
        "organization": organization_output,
        "derivative": derivative_output,
        "storage": storage_output,
        "registration": registration_output,
        "publish": publish_output,
    }
    paths = {
        "intake_report_path": intake_report_path,
        **{
            path_key: _stage_output_path(stage_outputs[stage_key])
            for path_key, stage_key in PRODUCTION_STAGE_REPORT_PATHS
        },
    }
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
        "paths": paths,
    }


__all__ = [
    "PRODUCTION_STAGE_REPORT_PATH_KEYS",
    "PRODUCTION_STAGE_REPORT_PATHS",
    "production_ingestion_result",
    "production_ingestion_result_from_stage_outputs",
]
