"""Pure execution helpers behind the map Dagster asset declarations.

The functions in this module keep Dagster asset definitions thin by handling
the concrete report-builder calls and output-file writes for map-ingestion
validation and standalone jobs.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping

from map.ingestion.dagster_report_writers import (
    positive_int_or_none as _positive_int_or_none,
    write_configured_report as _write_configured_report,
)
import map.ingestion.metadata_report as _metadata_report
from map.ingestion.metadata_report_options import (
    MetadataReportOptions as _MetadataReportOptions,
)
import map.ingestion.unsorted_intake as _unsorted_intake
from map.ingestion.unsorted_intake_options import (
    DEFAULT_SORTED_PREFIX as _DEFAULT_SORTED_PREFIX,
    UnsortedIntakeOptions as _UnsortedIntakeOptions,
)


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

    report = _metadata_report.build_sorted_media_metadata_report(
        sorted_metadata_options(config)
    )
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

    report = _unsorted_intake.build_unsorted_media_intake_report(
        unsorted_intake_options(config)
    )
    return _write_configured_report(config, "output_path", report)


def sorted_metadata_options(
    config: Mapping[str, Any],
) -> _MetadataReportOptions:
    """Build sorted metadata report options from Dagster asset config."""

    return _MetadataReportOptions(
        uri=str(config["s3_uri"]),
        endpoint_url=_endpoint_url(config),
        sample_limit=config.get("sample_limit", 25),
        max_sidecar_bytes=config.get("max_sidecar_bytes", 64_000),
        parse_sidecar_content=config.get("parse_sidecar_content", True),
        exclude_derivative_outputs=config.get("exclude_derivative_outputs", True),
        block_kml_dir=config.get("block_kml_dir") or None,
        parse_embedded_gps_content=config.get("parse_embedded_gps_content", False),
        max_embedded_gps_files_per_set=config.get(
            "max_embedded_gps_files_per_set",
            0,
        ),
        max_embedded_gps_sets=config.get("max_embedded_gps_sets", 0),
        max_embedded_gps_media_bytes=config.get("max_embedded_gps_media_bytes", 0),
        embedded_gps_max_points=config.get("embedded_gps_max_points", 500),
        embedded_gps_sample_every=config.get("embedded_gps_sample_every", 1),
        skip_embedded_gps_when_sidecar_points=config.get(
            "skip_embedded_gps_when_sidecar_points",
            True,
        ),
        embedded_gps_cache_root=config.get("embedded_gps_cache_root") or None,
        set_report_cache_root=config.get("set_report_cache_root") or None,
        record_extractor_outputs=config.get("record_extractor_outputs", False),
        extractor_local_root=config.get("extractor_local_root") or None,
        extractor_s3_temp_root=config.get("extractor_s3_temp_root") or None,
        max_extractor_input_bytes=config.get("max_extractor_input_bytes", 1_000_000_000),
        max_extractor_output_bytes=config.get("max_extractor_output_bytes", 64_000),
    )


def unsorted_intake_options(
    config: Mapping[str, Any],
) -> _UnsortedIntakeOptions:
    """Build unsorted intake report options from Dagster asset config."""

    return _UnsortedIntakeOptions(
        uri=str(config["s3_uri"]),
        endpoint_url=_endpoint_url(config),
        sorted_prefix=config.get("sorted_prefix", _DEFAULT_SORTED_PREFIX),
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
        embedded_gps_sample_every=config.get("embedded_gps_sample_every", 1),
        skip_embedded_gps_when_sidecar_points=config.get(
            "skip_embedded_gps_when_sidecar_points",
            True,
        ),
        embedded_gps_cache_root=config.get("embedded_gps_cache_root") or None,
        set_report_cache_root=config.get("set_report_cache_root") or None,
        partial_output_root=config.get("partial_output_root") or None,
        processed_copy_report_path=config.get("processed_copy_report_path") or None,
        record_extractor_outputs=config.get("record_extractor_outputs", False),
        extractor_local_root=config.get("extractor_local_root") or None,
        max_extractor_output_bytes=config.get("max_extractor_output_bytes", 64_000),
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
