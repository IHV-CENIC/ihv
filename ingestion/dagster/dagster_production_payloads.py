"""Production report payload builders for the map Dagster pipeline."""

from __future__ import annotations

from typing import Any, Mapping

from ingestion.dagster.dagster_artifact_io import ArtifactLocation as _ArtifactLocation

import ingestion.intake.asset_organizer as _asset_organizer
import ingestion.catalog.catalog_backends as _catalog_backends
import ingestion.dagster.dagster_report_writers as _dagster_report_writers
import ingestion.workflows.derivative_planning as _derivative_planning
import ingestion.workflows.publish_service as _publish_service
import ingestion.spatial.spatial_classifier as _spatial_classifier
import ingestion.catalog.stac_registrar as _stac_registrar
import ingestion.storage.storage_locations as _storage_locations
from common.values.numeric_values import positive_int_or_none as _positive_int_or_none


def spatial_classification_report_output(
    config: Mapping[str, Any],
    *,
    intake_report_path: str,
) -> tuple[_ArtifactLocation, dict[str, Any]]:
    """Build and write the production spatial-classification stage report."""

    report = _spatial_classifier.build_spatial_classification_report(
        intake_report_path,
        boundary_source=str(config["boundary_source"]),
        sorted_prefix=str(config["sorted_prefix"]),
    )
    return _dagster_report_writers.write_configured_report(
        config, "spatial_report_output_path", report
    )


def asset_organization_report_output(
    config: Mapping[str, Any],
    *,
    spatial_report_path: str,
) -> tuple[_ArtifactLocation, dict[str, Any]]:
    """Build and write the production asset-organization stage report."""

    report = _asset_organizer.build_asset_organization_report(
        spatial_report_path,
        root=str(config["asset_root"]),
    )
    return _dagster_report_writers.write_configured_report(
        config, "asset_organization_output_path", report
    )


def derivative_generation_report_output(
    config: Mapping[str, Any],
    *,
    organized_report_path: str,
) -> tuple[_ArtifactLocation, dict[str, Any]]:
    """Build and write the production derivative-planning stage report."""

    report = _derivative_planning.build_derivative_generation_report(organized_report_path)
    return _dagster_report_writers.write_configured_report(
        config, "derivative_report_output_path", report
    )


def storage_location_report_output(
    config: Mapping[str, Any],
    *,
    derivative_report_path: str,
) -> tuple[_ArtifactLocation, dict[str, Any]]:
    """Build and write the production storage-location stage report."""

    report = _storage_locations.build_storage_location_report(derivative_report_path)
    return _dagster_report_writers.write_configured_report(
        config, "storage_location_report_output_path", report
    )


def stac_registration_report_output(
    config: Mapping[str, Any],
    *,
    derivative_report_path: str,
) -> tuple[_ArtifactLocation, dict[str, Any]]:
    """Register production report sets and write the STAC registration report."""

    store = _catalog_backends.catalog_store_from_config(config, str(config["store_root"]))
    report = _stac_registrar.register_report_stac_items_from_path(
        derivative_report_path,
        store,
        max_sets=_positive_int_or_none(config.get("max_register_sets")),
    )
    return _dagster_report_writers.write_configured_report(
        config, "stac_registration_report_output_path", report
    )


def publish_report_output(
    config: Mapping[str, Any],
    *,
    registration_report: Mapping[str, Any],
) -> tuple[_ArtifactLocation, dict[str, Any]]:
    """Apply the production publish decision and write the publish report."""

    store = _catalog_backends.catalog_store_from_config(config, str(config["store_root"]))
    report = _publish_service.apply_publish_report(
        registration_report,
        store,
        catalog_only=bool(config.get("catalog_only")),
        report_uri=str(config["stac_registration_report_output_path"]),
    )
    return _dagster_report_writers.write_configured_report(
        config, "publish_report_output_path", report
    )


__all__ = [
    "asset_organization_report_output",
    "derivative_generation_report_output",
    "publish_report_output",
    "spatial_classification_report_output",
    "stac_registration_report_output",
    "storage_location_report_output",
]
