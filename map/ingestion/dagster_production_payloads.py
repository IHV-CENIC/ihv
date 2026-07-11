"""Production report payload builders for the map Dagster pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from map.ingestion import asset_organizer as _asset_organizer
from map.ingestion import derivative_generator as _derivative_generator
from map.ingestion import publish_service as _publish_service
from map.ingestion import spatial_classifier as _spatial_classifier
from map.ingestion import stac_registrar as _stac_registrar
from map.ingestion import storage_locations as _storage_locations
from map.ingestion import store as _store
from map.ingestion import dagster_report_writers as _dagster_report_writers


def spatial_classification_report_output(
    config: Mapping[str, Any],
    *,
    intake_report_path: str,
) -> tuple[Path, dict[str, Any]]:
    """Build and write the production spatial-classification stage report."""

    report = _spatial_classifier.build_spatial_classification_report(
        intake_report_path,
        boundary_source=str(config["block_kml_dir"]),
        sorted_prefix=str(config["sorted_prefix"]),
    )
    return _dagster_report_writers.write_configured_report(
        config, "spatial_report_output_path", report
    )


def asset_organization_report_output(
    config: Mapping[str, Any],
    *,
    spatial_report_path: str,
) -> tuple[Path, dict[str, Any]]:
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
) -> tuple[Path, dict[str, Any]]:
    """Build and write the production derivative-planning stage report."""

    report = _derivative_generator.build_derivative_generation_report(organized_report_path)
    return _dagster_report_writers.write_configured_report(
        config, "derivative_report_output_path", report
    )


def storage_location_report_output(
    config: Mapping[str, Any],
    *,
    derivative_report_path: str,
) -> tuple[Path, dict[str, Any]]:
    """Build and write the production storage-location stage report."""

    report = _storage_locations.build_storage_location_report(derivative_report_path)
    return _dagster_report_writers.write_configured_report(
        config, "storage_location_report_output_path", report
    )


def stac_registration_report_output(
    config: Mapping[str, Any],
    *,
    derivative_report_path: str,
) -> tuple[Path, dict[str, Any]]:
    """Register production report sets and write the STAC registration report."""

    store = _store.catalog_store_from_config(config, str(config["store_root"]))
    report = _stac_registrar.register_report_stac_items_from_path(
        derivative_report_path,
        store,
        max_sets=_dagster_report_writers.positive_int_or_none(
            config.get("max_register_sets")
        ),
    )
    return _dagster_report_writers.write_configured_report(
        config, "stac_registration_report_output_path", report
    )


def publish_report_output(
    config: Mapping[str, Any],
    *,
    registration_report: Mapping[str, Any],
) -> tuple[Path, dict[str, Any]]:
    """Apply the production publish decision and write the publish report."""

    store = _store.catalog_store_from_config(config, str(config["store_root"]))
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
