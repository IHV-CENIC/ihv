"""Pure execution helpers behind the map Dagster asset declarations.

The functions in this module keep Dagster asset definitions thin by handling
the concrete report-builder calls, output-file writes, and compact payload
shaping for map-ingestion validation and production jobs.
"""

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
    """Batch-register discovered sorted S3 media sets for a Dagster asset.

    Args:
        config: Dagster op config with the source ``s3_uri``, store settings,
            optional endpoint override, and optional scan limits.
        default_store_root: Local catalog root used when ``config`` selects the
            default local store.

    Returns:
        Registration summary fields from the pipeline plus the selected store
        root and store kind for Dagster metadata.
    """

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
    """Build and write the sorted-media metadata report.

    Args:
        config: Dagster op config containing sorted-media source settings,
            output path, sidecar parsing options, and extractor-output options.

    Returns:
        The written report path and the JSON-serializable report payload.
    """

    report = build_sorted_media_metadata_report(_sorted_metadata_options(config))
    return _write_configured_report(config, "output_path", report)


def unsorted_intake_report_output(
    config: Mapping[str, Any],
) -> tuple[Path, dict[str, Any]]:
    """Build and write the unsorted-media intake report.

    Args:
        config: Dagster op config containing unsorted source settings, output
            path, sampling limits, sidecar parsing, embedded GPS parsing, and
            extractor-output options.

    Returns:
        The written report path and the JSON-serializable report payload.
    """

    report = build_unsorted_media_intake_report(_unsorted_intake_options(config))
    return _write_configured_report(config, "output_path", report)


def spatial_classification_report_output(
    config: Mapping[str, Any],
    *,
    intake_report_path: str,
) -> tuple[Path, dict[str, Any]]:
    """Build and write the production spatial-classification stage report.

    Args:
        config: Production Dagster op config with boundary source, sorted
            prefix, and spatial report output path.
        intake_report_path: Path to the upstream unsorted-intake report.

    Returns:
        The written spatial report path and report payload.
    """

    report = build_spatial_classification_report(
        intake_report_path,
        boundary_source=str(config["block_kml_dir"]),
        sorted_prefix=str(config["sorted_prefix"]),
    )
    return _write_configured_report(config, "spatial_report_output_path", report)


def asset_organization_report_output(
    config: Mapping[str, Any],
    *,
    spatial_report_path: str,
) -> tuple[Path, dict[str, Any]]:
    """Build and write the production asset-organization stage report.

    Args:
        config: Production Dagster op config with asset root and report output
            path.
        spatial_report_path: Path to the upstream spatial-classification report.

    Returns:
        The written asset-organization report path and report payload.
    """

    report = build_asset_organization_report(
        spatial_report_path,
        root=str(config["asset_root"]),
    )
    return _write_configured_report(config, "asset_organization_output_path", report)


def derivative_generation_report_output(
    config: Mapping[str, Any],
    *,
    organized_report_path: str,
) -> tuple[Path, dict[str, Any]]:
    """Build and write the production derivative-planning stage report.

    Args:
        config: Production Dagster op config with derivative report output path.
        organized_report_path: Path to the upstream asset-organization report.

    Returns:
        The written derivative-planning report path and report payload.
    """

    report = build_derivative_generation_report(organized_report_path)
    return _write_configured_report(config, "derivative_report_output_path", report)


def storage_location_report_output(
    config: Mapping[str, Any],
    *,
    derivative_report_path: str,
) -> tuple[Path, dict[str, Any]]:
    """Build and write the production storage-location stage report.

    Args:
        config: Production Dagster op config with storage-location report output
            path.
        derivative_report_path: Path to the upstream derivative-planning report.

    Returns:
        The written storage-location report path and report payload.
    """

    report = build_storage_location_report(derivative_report_path)
    return _write_configured_report(config, "storage_location_report_output_path", report)


def stac_registration_report_output(
    config: Mapping[str, Any],
    *,
    derivative_report_path: str,
) -> tuple[Path, dict[str, Any]]:
    """Register production report sets and write the STAC registration report.

    Args:
        config: Production Dagster op config with catalog-store settings,
            registration report output path, and optional registration limit.
        derivative_report_path: Path to the upstream derivative-planning report.

    Returns:
        The written STAC registration report path and report payload.
    """

    store = catalog_store_from_config(config, str(config["store_root"]))
    report = register_report_stac_items_from_path(
        derivative_report_path,
        store,
        max_sets=_positive_int_or_none(config.get("max_register_sets")),
    )
    return _write_configured_report(config, "stac_registration_report_output_path", report)


def publish_report_output(
    config: Mapping[str, Any],
    *,
    registration_report: Mapping[str, Any],
) -> tuple[Path, dict[str, Any]]:
    """Apply the production publish decision and write the publish report.

    Args:
        config: Production Dagster op config with catalog-store settings,
            publish report output path, source registration report path, and
            catalog-only mode.
        registration_report: In-memory STAC registration report from the
            upstream stage.

    Returns:
        The written publish report path and report payload.
    """

    store = catalog_store_from_config(config, str(config["store_root"]))
    report = apply_publish_report(
        registration_report,
        store,
        catalog_only=bool(config.get("catalog_only")),
        report_uri=str(config["stac_registration_report_output_path"]),
    )
    return _write_configured_report(config, "publish_report_output_path", report)


def report_stage_output(path: Path, report: Mapping[str, Any]) -> dict[str, Any]:
    """Return the stable Dagster output payload for one report stage.

    Args:
        path: Filesystem path where the stage report was written.
        report: JSON-serializable stage report containing an optional
            ``summary`` object.

    Returns:
        Compact Dagster payload with the output path and summary dictionary.
    """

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
    """Write compact operator-review artifacts for one intake report.

    Args:
        intake_output_path: Path to the unsorted-media intake report.
        output_base_path: Base path for the generated Markdown, CSV, and JSON
            review-table artifacts.

    Returns:
        JSON-serializable review-table artifact summary.
    """

    return write_unsorted_review_table_artifacts(intake_output_path, output_base_path)


def validation_reports_summary(defaults: Mapping[str, Any]) -> dict[str, Any]:
    """Summarize the file-backed full validation reports.

    Args:
        defaults: Validation report defaults with output paths and sorted
            catalog root.

    Returns:
        File-backed output payloads for unsorted intake, review table, sorted
        metadata, and sorted registration stages.
    """

    return {
        "unsorted_intake": json_report_output(str(defaults["unsorted_intake_output_path"])),
        "unsorted_review_table": review_table_output(
            str(defaults["unsorted_review_table_output_base"])
        ),
        "sorted_metadata": json_report_output(str(defaults["sorted_metadata_output_path"])),
        "sorted_registration": sorted_registration_output(
            str(defaults["sorted_validation_store_root"])
        ),
    }


def validation_reports_metadata_summary(summary: Mapping[str, Any]) -> dict[str, Any]:
    """Return the compact JSON metadata summary for the validation asset.

    Args:
        summary: Full validation summary payload from
            :func:`validation_reports_summary`.

    Returns:
        Compact metadata payload suitable for a Dagster materialization.
    """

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


def _write_configured_report(
    config: Mapping[str, Any],
    output_path_key: str,
    report: dict[str, Any],
) -> tuple[Path, dict[str, Any]]:
    """Write one report to its configured output path and return the stable pair."""

    path = Path(str(config[output_path_key]))
    _write_json_report(path, report)
    return path, report


def _write_json_report(path: Path, report: Mapping[str, Any]) -> None:
    """Write one report payload as stable JSON, creating parent directories.

    Args:
        path: Destination JSON report path.
        report: JSON-serializable report payload to write.
    """

    write_json(path, report, create_parents=True, sort_keys=True)
