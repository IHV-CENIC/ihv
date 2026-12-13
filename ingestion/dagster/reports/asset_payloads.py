"""Pure execution helpers behind the map Dagster asset declarations.

The functions in this module keep Dagster asset definitions thin by handling
the concrete report-builder calls and output-file writes for map-ingestion
validation and standalone jobs.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Mapping

import ingestion.intake.unsorted_intake as _unsorted_intake
import ingestion.sorting.metadata_report.report as _metadata_report
from common.values.numeric_values import positive_int_or_none as _positive_int_or_none
from ingestion.dagster.reports.writers import (
    write_configured_report as _write_configured_report,
)
from ingestion.intake.unsorted_intake_options import (
    DEFAULT_SORTED_PREFIX as _DEFAULT_SORTED_PREFIX,
)
from ingestion.intake.unsorted_intake_options import (
    UnsortedIntakeOptions as _UnsortedIntakeOptions,
)
from ingestion.media.capture.gallery import publish_report_gallery as _publish_report_gallery
from ingestion.media.media_inspection_options import (
    MediaInspectionOptions as _MediaInspectionOptions,
)
from ingestion.sorting.metadata_report.options import (
    MetadataReportOptions as _MetadataReportOptions,
)
from ingestion.storage.report_artifacts import ArtifactLocation as _ArtifactLocation


def sorted_metadata_report_output(
    config: Mapping[str, Any],
) -> tuple[_ArtifactLocation, dict[str, Any]]:
    """Build and write the sorted-media metadata report.

    Args:
        config: Dagster op config containing sorted-media source settings,
            output path, sidecar parsing options, and extractor-output options.

    Returns:
        The written report path and the JSON-serializable report payload.
    """

    observed_at = datetime.now(timezone.utc).isoformat()
    report = _metadata_report.build_sorted_media_metadata_report(
        sorted_metadata_options(config)
    )
    output = _write_configured_report(config, "output_path", report)
    _publish_report_gallery(
        report,
        "sorted",
        complete=True,
        boundary_source=config.get("boundary_source"),
        observed_at=observed_at,
    )
    return output


def unsorted_intake_report_output(
    config: Mapping[str, Any],
) -> tuple[_ArtifactLocation, dict[str, Any]]:
    """Build and write the unsorted-media intake report.

    Args:
        config: Dagster op config containing unsorted source settings, output
            path, sampling limits, sidecar parsing, embedded GPS parsing, and
            extractor-output options.

    Returns:
        The written report path and the JSON-serializable report payload.
    """

    observed_at = datetime.now(timezone.utc).isoformat()
    report = _unsorted_intake.build_unsorted_media_intake_report(
        unsorted_intake_options(config)
    )
    output = _write_configured_report(config, "output_path", report)
    _publish_report_gallery(
        report,
        "unsorted",
        complete=not config.get("max_sets"),
        boundary_source=config.get("boundary_source"),
        observed_at=observed_at,
    )
    return output


def sorted_metadata_options(
    config: Mapping[str, Any],
) -> _MetadataReportOptions:
    """Build sorted metadata report options from Dagster asset config."""

    media_inspection = _MediaInspectionOptions.from_mapping(config)
    return _MetadataReportOptions(
        uri=str(config["s3_uri"]),
        endpoint_url=_endpoint_url(config),
        sample_limit=config.get("sample_limit", 25),
        max_sidecar_bytes=config.get("max_sidecar_bytes", 64_000),
        parse_sidecar_content=config.get("parse_sidecar_content", True),
        exclude_derivative_outputs=config.get("exclude_derivative_outputs", True),
        boundary_source=config.get("boundary_source") or None,
        extractor_s3_temp_root=config.get("extractor_s3_temp_root") or None,
        max_extractor_input_bytes=config.get("max_extractor_input_bytes", 1_000_000_000),
        **media_inspection.as_kwargs(),
    )


def unsorted_intake_options(
    config: Mapping[str, Any],
) -> _UnsortedIntakeOptions:
    """Build unsorted intake report options from Dagster asset config."""

    media_inspection = _MediaInspectionOptions.from_mapping(config)
    return _UnsortedIntakeOptions(
        uri=str(config["s3_uri"]),
        endpoint_url=_endpoint_url(config),
        sorted_prefix=config.get("sorted_prefix", _DEFAULT_SORTED_PREFIX),
        sample_limit=config.get("sample_limit", 25),
        max_sets=_positive_int_or_none(config.get("max_sets")),
        max_sidecar_bytes=config.get("max_sidecar_bytes", 64_000),
        parse_sidecar_content=config.get("parse_sidecar_content", False),
        boundary_source=config.get("boundary_source") or None,
        partial_output_root=config.get("partial_output_root") or None,
        processed_copy_report_path=config.get("processed_copy_report_path") or None,
        i360_reference_report_path=config.get("i360_reference_report_path") or None,
        **media_inspection.as_kwargs(),
    )


def _endpoint_url(config: Mapping[str, Any]) -> str | None:
    """Return the config endpoint override or the process default."""

    return config.get("endpoint_url") or os.environ.get("S3_ENDPOINT_URL")


__all__ = [
    "sorted_metadata_options",
    "sorted_metadata_report_output",
    "unsorted_intake_options",
    "unsorted_intake_report_output",
]
