"""Build Dagster production-result payloads for map ingestion.

This module contains the pure production result-shaping layer used by Dagster
assets and tests. It coordinates report-stage helpers and summarizes
file-backed artifacts without importing Dagster runtime types. Stage builders,
sequence helpers, and output serializers remain private dependencies.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from map.ingestion.dagster_production_payloads import (
    asset_organization_report_output as _asset_organization_report_output,
    derivative_generation_report_output as _derivative_generation_report_output,
    publish_report_output as _publish_report_output,
    spatial_classification_report_output as _spatial_classification_report_output,
    stac_registration_report_output as _stac_registration_report_output,
    storage_location_report_output as _storage_location_report_output,
)
from map.ingestion.dagster_production_sequence import (
    production_pipeline_sequence as _production_pipeline_sequence,
)
from map.ingestion.dagster_stage_outputs import report_stage_output as _report_stage_output

PRODUCTION_STAGE_REPORT_PATHS: tuple[tuple[str, str], ...] = (
    ("spatial_report_path", "spatial"),
    ("asset_organization_report_path", "organization"),
    ("derivative_report_path", "derivative"),
    ("storage_location_report_path", "storage"),
    ("stac_registration_report_path", "registration"),
    ("publish_report_path", "publish"),
)

PRODUCTION_STAGE_SUMMARIES: tuple[tuple[str, str, str | None], ...] = (
    ("asset_organization", "organization", "asset_organization"),
    ("derivative_generation", "derivative", "derivative_generation"),
    ("publish", "publish", None),
    ("spatial_classification", "spatial", "spatial_classification"),
    ("stac_registration", "registration", None),
    ("storage_locations", "storage", None),
)

PRODUCTION_STAGE_REPORT_PATH_KEYS: tuple[str, ...] = tuple(
    path_key for path_key, _stage_key in PRODUCTION_STAGE_REPORT_PATHS
)


@dataclass(frozen=True)
class ProductionStageOutputs:
    """Explicit stage outputs for the final production summary."""

    intake_report_path: str
    spatial: Mapping[str, Any]
    organization: Mapping[str, Any]
    derivative: Mapping[str, Any]
    storage: Mapping[str, Any]
    registration: Mapping[str, Any]
    publish: Mapping[str, Any]

    def by_stage(self) -> dict[str, Mapping[str, Any]]:
        """Return stage outputs keyed by canonical production stage name."""

        return {
            "spatial": self.spatial,
            "organization": self.organization,
            "derivative": self.derivative,
            "storage": self.storage,
            "registration": self.registration,
            "publish": self.publish,
        }


def _stage_output_path(stage_output: Mapping[str, Any]) -> str:
    """Return the string path emitted by a production stage output."""

    return str(stage_output.get("output_path") or "")


def _stage_summary(stage_output: Mapping[str, Any]) -> dict[str, Any]:
    """Return the summary payload emitted by a production stage output."""

    return dict(stage_output.get("summary") or {})


def _production_stage_paths(
    intake_report_path: str,
    stage_outputs: Mapping[str, Mapping[str, Any]],
) -> dict[str, str]:
    """Return final production report paths from named stage outputs."""

    return {
        "intake_report_path": intake_report_path,
        **{
            path_key: _stage_output_path(stage_outputs[stage_key])
            for path_key, stage_key in PRODUCTION_STAGE_REPORT_PATHS
        },
    }


def _production_stage_summaries(
    stage_outputs: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Return final production summary entries from named stage outputs."""

    summaries: dict[str, Any] = {}
    for summary_key, stage_key, nested_key in PRODUCTION_STAGE_SUMMARIES:
        stage_summary = _stage_summary(stage_outputs[stage_key])
        summaries[summary_key] = (
            dict(stage_summary.get(nested_key) or {}) if nested_key else stage_summary
        )
    return summaries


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

    spatial_path, spatial_report = _spatial_classification_report_output(
        config,
        intake_report_path=intake_report_path,
    )
    organized_path, organization_report = _asset_organization_report_output(
        config,
        spatial_report_path=str(spatial_path),
    )
    derivatives_path, derivative_report = _derivative_generation_report_output(
        config,
        organized_report_path=str(organized_path),
    )
    storage_path, storage_report = _storage_location_report_output(
        config,
        derivative_report_path=str(derivatives_path),
    )
    registration_path, registration_report = _stac_registration_report_output(
        config,
        derivative_report_path=str(derivatives_path),
    )
    publish_path, publish_report = _publish_report_output(
        config,
        registration_report=registration_report,
    )

    return production_ingestion_result_from_stage_outputs(
        config,
        ProductionStageOutputs(
            intake_report_path=intake_report_path,
            spatial=_report_stage_output(spatial_path, spatial_report),
            organization=_report_stage_output(organized_path, organization_report),
            derivative=_report_stage_output(derivatives_path, derivative_report),
            storage=_report_stage_output(storage_path, storage_report),
            registration=_report_stage_output(registration_path, registration_report),
            publish=_report_stage_output(publish_path, publish_report),
        ),
    )


def production_ingestion_result_from_stage_outputs(
    config: Mapping[str, Any],
    stage_outputs: ProductionStageOutputs,
) -> dict[str, Any]:
    """Build the final production summary from explicit Dagster stage outputs.

    Dagster assets call this variant when each stage has already materialized
    independently. The function trusts the supplied stage payloads and only
    extracts their summaries and output paths.

    Args:
        config: Minimal production config containing ``store_kind`` and
            ``catalog_only`` values for the final summary.
        stage_outputs: Typed container for the original unsorted-intake report
            path and each explicit production stage output payload.

    Returns:
        JSON-serializable production summary with stage summaries and report
        paths.

    Examples:
        >>> result = production_ingestion_result_from_stage_outputs(
        ...     {"store_kind": "local", "catalog_only": True},
        ...     ProductionStageOutputs(
        ...         intake_report_path="tmp/intake.json",
        ...         spatial={"output_path": "tmp/spatial.json", "summary": {}},
        ...         organization={"output_path": "tmp/organized.json", "summary": {}},
        ...         derivative={"output_path": "tmp/derivatives.json", "summary": {}},
        ...         storage={"output_path": "tmp/storage.json", "summary": {}},
        ...         registration={"output_path": "tmp/registered.json", "summary": {}},
        ...         publish={"output_path": "tmp/publish.json", "summary": {}},
        ...     ),
        ... )
        >>> result["summary"]["catalog_only"]
        True
    """

    stage_outputs_by_name = stage_outputs.by_stage()
    stage_summaries = _production_stage_summaries(stage_outputs_by_name)
    return {
        "summary": {
            "store_kind": str(config.get("store_kind") or "local"),
            "catalog_only": bool(config.get("catalog_only")),
            "pipeline_sequence": _production_pipeline_sequence(),
            **stage_summaries,
        },
        "paths": _production_stage_paths(
            stage_outputs.intake_report_path,
            stage_outputs_by_name,
        ),
    }


__all__ = [
    "PRODUCTION_STAGE_REPORT_PATH_KEYS",
    "PRODUCTION_STAGE_REPORT_PATHS",
    "PRODUCTION_STAGE_SUMMARIES",
    "ProductionStageOutputs",
    "production_ingestion_result",
    "production_ingestion_result_from_stage_outputs",
]
