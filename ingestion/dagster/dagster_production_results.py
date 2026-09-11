"""Shape pure final-result payloads for the Dagster production pipeline.

The stage-eight summary asset supplies already materialized outputs through the typed
``ProductionStageOutputs`` contract. This owner extracts paths and summaries without invoking
report builders, writing files, or importing Dagster runtime types.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from ingestion.dagster.dagster_production_sequence import (
    production_pipeline_sequence as _production_pipeline_sequence,
)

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
    """Carry explicit stage outputs into the final production summary.

    Attributes:
        intake_report_path: Upstream unsorted-intake report path.
        spatial: Spatial-classification stage output.
        organization: Asset-organization stage output.
        derivative: Derivative-planning stage output.
        storage: Storage-location stage output.
        registration: STAC-registration stage output.
        publish: Publish-decision stage output.
    """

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


def production_ingestion_result_from_stage_outputs(
    config: Mapping[str, Any],
    stage_outputs: ProductionStageOutputs,
) -> dict[str, Any]:
    """Build the final production summary from explicit Dagster stage outputs.

    Dagster assets call this function after each stage has materialized independently. The
    function trusts the supplied stage payloads and only extracts their summaries and paths.

    Args:
        config: Minimal production config containing ``store_kind`` and
            ``catalog_only`` values for the final summary.
        stage_outputs: Typed container for the original unsorted-intake report
            path and each explicit production stage output payload.

    Returns:
        JSON-serializable production summary with stage summaries and report paths.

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
    "production_ingestion_result_from_stage_outputs",
]
