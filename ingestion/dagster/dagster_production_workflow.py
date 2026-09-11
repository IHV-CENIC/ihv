"""Execute the report-driven production workflow outside staged Dagster assets.

This owner invokes the six effectful report stages in production order and then delegates final
payload shaping to ``dagster_production_results``. Dagster's staged job calls the same report
builders from its individual assets instead.
"""

from __future__ import annotations

from typing import Any, Mapping

from ingestion.dagster.dagster_production_payloads import (
    asset_organization_report_output as _asset_organization_report_output,
    derivative_generation_report_output as _derivative_generation_report_output,
    publish_report_output as _publish_report_output,
    spatial_classification_report_output as _spatial_classification_report_output,
    stac_registration_report_output as _stac_registration_report_output,
    storage_location_report_output as _storage_location_report_output,
)
from ingestion.dagster.dagster_production_results import (
    ProductionStageOutputs as _ProductionStageOutputs,
    production_ingestion_result_from_stage_outputs as _result_from_stage_outputs,
)
from ingestion.dagster.dagster_stage_outputs import report_stage_output as _report_stage_output


def production_ingestion_result(
    config: Mapping[str, Any],
    *,
    intake_report_path: str,
) -> dict[str, Any]:
    """Run the report-driven production ingestion workflow from one intake report.

    This helper executes spatial classification, asset organization, derivative planning,
    storage-location reporting, STAC registration, and publish-decision reporting in order.
    Each stage writes its configured report before the final summary is assembled.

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

    return _result_from_stage_outputs(
        config,
        _ProductionStageOutputs(
            intake_report_path=intake_report_path,
            spatial=_report_stage_output(spatial_path, spatial_report),
            organization=_report_stage_output(organized_path, organization_report),
            derivative=_report_stage_output(derivatives_path, derivative_report),
            storage=_report_stage_output(storage_path, storage_report),
            registration=_report_stage_output(registration_path, registration_report),
            publish=_report_stage_output(publish_path, publish_report),
        ),
    )


__all__ = ["production_ingestion_result"]
