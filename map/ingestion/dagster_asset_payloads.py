"""Pure execution helpers behind the map Dagster asset declarations."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping

from map.ingestion.dagster_outputs import (
    json_report_output,
    review_table_output,
    sorted_registration_output,
)
from map.ingestion.asset_organizer import build_asset_organization_report
from map.ingestion.derivative_generator import build_derivative_generation_report
from map.ingestion.metadata_report import (
    MetadataReportOptions,
    build_sorted_media_metadata_report,
)
from map.ingestion.pipeline import register_sorted_media_scan
from map.ingestion.publish_service import apply_publish_report
from map.ingestion.review_table import write_unsorted_review_table_artifacts
from map.ingestion.spatial_classifier import build_spatial_classification_report
from map.ingestion.storage_locations import build_storage_location_report
from map.ingestion.stac_registrar import register_report_stac_items_from_path
from map.ingestion.store import catalog_store_from_config
from map.ingestion.unsorted_intake import (
    DEFAULT_SORTED_PREFIX,
    UnsortedIntakeOptions,
    build_unsorted_media_intake_report,
)
from scripts.json_helpers import write_json


def sorted_registration_summary(
    config: Mapping[str, Any],
    *,
    default_store_root: str,
) -> dict[str, Any]:
    """Batch-register discovered sorted S3 media sets and return the asset payload."""

    max_sets = int(config.get("max_sets") or 0)
    summary = register_sorted_media_scan(
        catalog_store_from_config(config, default_store_root),
        uri=str(config["s3_uri"]),
        endpoint_url=config.get("endpoint_url") or os.environ.get("S3_ENDPOINT_URL"),
        max_sets=max_sets if max_sets > 0 else None,
        sample_limit=config.get("sample_limit", 25),
    )
    return {
        **summary,
        "store_root": config["store_root"],
        "store_kind": config.get("store_kind", "local"),
    }


def sorted_metadata_report_output(
    config: Mapping[str, Any],
) -> tuple[Path, dict[str, Any]]:
    """Build and write the sorted-media metadata report."""

    report = build_sorted_media_metadata_report(_sorted_metadata_options(config))
    path = Path(str(config["output_path"]))
    _write_json_report(path, report)
    return path, report


def unsorted_intake_report_output(
    config: Mapping[str, Any],
) -> tuple[Path, dict[str, Any]]:
    """Build and write the unsorted-media intake report."""

    report = build_unsorted_media_intake_report(_unsorted_intake_options(config))
    path = Path(str(config["output_path"]))
    _write_json_report(path, report)
    return path, report


def spatial_classification_report_output(
    config: Mapping[str, Any],
    *,
    intake_report_path: str,
) -> tuple[Path, dict[str, Any]]:
    """Build and write the production spatial-classification stage report."""

    path = Path(str(config["spatial_report_output_path"]))
    report = build_spatial_classification_report(
        intake_report_path,
        boundary_source=str(config["block_kml_dir"]),
        sorted_prefix=str(config["sorted_prefix"]),
    )
    _write_json_report(path, report)
    return path, report


def asset_organization_report_output(
    config: Mapping[str, Any],
    *,
    spatial_report_path: str,
) -> tuple[Path, dict[str, Any]]:
    """Build and write the production asset-organization stage report."""

    path = Path(str(config["asset_organization_output_path"]))
    report = build_asset_organization_report(
        spatial_report_path,
        root=str(config["asset_root"]),
    )
    _write_json_report(path, report)
    return path, report


def derivative_generation_report_output(
    config: Mapping[str, Any],
    *,
    organized_report_path: str,
) -> tuple[Path, dict[str, Any]]:
    """Build and write the production derivative-planning stage report."""

    path = Path(str(config["derivative_report_output_path"]))
    report = build_derivative_generation_report(organized_report_path)
    _write_json_report(path, report)
    return path, report


def storage_location_report_output(
    config: Mapping[str, Any],
    *,
    derivative_report_path: str,
) -> tuple[Path, dict[str, Any]]:
    """Build and write the production storage-location stage report."""

    path = Path(str(config["storage_location_report_output_path"]))
    report = build_storage_location_report(derivative_report_path)
    _write_json_report(path, report)
    return path, report


def stac_registration_report_output(
    config: Mapping[str, Any],
    *,
    derivative_report_path: str,
) -> tuple[Path, dict[str, Any]]:
    """Register production report sets and write the STAC registration report."""

    path = Path(str(config["stac_registration_report_output_path"]))
    store = catalog_store_from_config(config, str(config["store_root"]))
    report = register_report_stac_items_from_path(
        derivative_report_path,
        store,
        max_sets=_positive_int_or_none(config.get("max_register_sets")),
    )
    _write_json_report(path, report)
    return path, report


def publish_report_output(
    config: Mapping[str, Any],
    *,
    registration_report: Mapping[str, Any],
) -> tuple[Path, dict[str, Any]]:
    """Apply the production publish decision and write the publish report."""

    path = Path(str(config["publish_report_output_path"]))
    store = catalog_store_from_config(config, str(config["store_root"]))
    report = apply_publish_report(
        registration_report,
        store,
        catalog_only=bool(config.get("catalog_only")),
        report_uri=str(config["stac_registration_report_output_path"]),
    )
    _write_json_report(path, report)
    return path, report


def report_stage_output(path: Path, report: Mapping[str, Any]) -> dict[str, Any]:
    """Return the stable Dagster output payload for one report stage."""

    return {
        "output_path": str(path),
        "summary": dict(report.get("summary") or {}),
    }


def _sorted_metadata_options(config: Mapping[str, Any]) -> MetadataReportOptions:
    """Build sorted metadata report options from Dagster asset config."""

    return MetadataReportOptions(
        uri=str(config["s3_uri"]),
        endpoint_url=_endpoint_url(config),
        max_sidecar_bytes=config.get("max_sidecar_bytes", 64_000),
        parse_sidecar_content=config.get("parse_sidecar_content", True),
        record_extractor_outputs=config.get("record_extractor_outputs", False),
        extractor_local_root=config.get("extractor_local_root") or None,
        max_extractor_output_bytes=config.get("max_extractor_output_bytes", 64_000),
    )


def _unsorted_intake_options(config: Mapping[str, Any]) -> UnsortedIntakeOptions:
    """Build unsorted intake report options from Dagster asset config."""

    return UnsortedIntakeOptions(
        uri=str(config["s3_uri"]),
        endpoint_url=_endpoint_url(config),
        sorted_prefix=config.get("sorted_prefix", DEFAULT_SORTED_PREFIX),
        sample_limit=config.get("sample_limit", 25),
        max_sets=_positive_int_or_none(config.get("max_sets")),
        max_sidecar_bytes=config.get("max_sidecar_bytes", 64_000),
        parse_sidecar_content=config.get("parse_sidecar_content", False),
        block_kml_dir=config.get("block_kml_dir") or None,
        parse_embedded_gps_content=config.get("parse_embedded_gps_content", False),
        max_embedded_gps_files_per_set=config.get(
            "max_embedded_gps_files_per_set",
            0,
        ),
        max_embedded_gps_sets=config.get("max_embedded_gps_sets", 0),
        max_embedded_gps_media_bytes=config.get("max_embedded_gps_media_bytes", 0),
        embedded_gps_max_points=config.get("embedded_gps_max_points", 500),
        record_extractor_outputs=config.get("record_extractor_outputs", False),
        extractor_local_root=config.get("extractor_local_root") or None,
        max_extractor_output_bytes=config.get("max_extractor_output_bytes", 64_000),
    )


def _endpoint_url(config: Mapping[str, Any]) -> str | None:
    """Return the config endpoint override or the process default."""

    return config.get("endpoint_url") or os.environ.get("S3_ENDPOINT_URL")


def _positive_int_or_none(value: Any) -> int | None:
    """Convert a Dagster integer config value where zero means unbounded."""

    count = int(value or 0)
    return count if count > 0 else None


def unsorted_review_table_artifacts(
    intake_output_path: str,
    output_base_path: str,
) -> dict[str, Any]:
    """Write compact operator-review artifacts for one intake report."""

    return write_unsorted_review_table_artifacts(intake_output_path, output_base_path)


def validation_reports_summary(defaults: Mapping[str, Any]) -> dict[str, Any]:
    """Summarize the file-backed full validation reports."""

    return {
        "unsorted_intake": json_report_output(str(defaults["unsorted_intake_output_path"])),
        "unsorted_review_table": review_table_output(
            str(defaults["unsorted_review_table_output_base"])
        ),
        "sorted_metadata": json_report_output(
            str(defaults["sorted_metadata_output_path"])
        ),
        "sorted_registration": sorted_registration_output(
            str(defaults["sorted_validation_store_root"])
        ),
    }


def validation_reports_metadata_summary(summary: Mapping[str, Any]) -> dict[str, Any]:
    """Return the compact JSON metadata summary for the validation asset."""

    review_table = dict(summary.get("unsorted_review_table") or {})
    sorted_metadata = dict(summary.get("sorted_metadata") or {})
    sorted_registration = dict(summary.get("sorted_registration") or {})
    return {
        "unsorted": dict(summary.get("unsorted_intake") or {}).get("summary", {}),
        "sorted_metadata": sorted_metadata.get("summary", {}),
        "sorted_registration": {
            "store_root": sorted_registration.get("store_root"),
            "registered_count": sorted_registration.get("registered_count", 0),
            "review_needed_count": sorted_registration.get("review_needed_count", 0),
        },
        "review_table": review_table.get("summary", {}),
    }


def _write_json_report(path: Path, report: Mapping[str, Any]) -> None:
    write_json(path, report, create_parents=True, sort_keys=True)
