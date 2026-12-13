"""Dagster config schemas for operator-facing map ingestion assets.

The module owns the exported schemas and defaults; source configuration, Dagster type
constructors, and schema-building helpers remain private implementation dependencies.
"""

from __future__ import annotations

from ingestion.dagster.config.operational_config import (
    REVIEWED_COVERAGE_DEFAULTS as _REVIEWED_COVERAGE_DEFAULTS,
)
from ingestion.dagster.config.operational_config import (
    UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS as _UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS,
)
from ingestion.dagster.config.run_config import (
    unsorted_review_intake_defaults as _unsorted_review_intake_defaults,
)
from ingestion.dagster.config.schema import (
    config_schema_from_defaults as _config_schema_from_defaults,
)
from ingestion.dagster.sorted.media_defaults import (
    SORTED_MEDIA_METADATA_REPORT_DEFAULTS as _SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
)
from ingestion.dagster.sorted.media_defaults import (
    SORTED_MEDIA_REGISTRATION_DEFAULTS as _SORTED_MEDIA_REGISTRATION_DEFAULTS,
)

from dagster import Bool as _Bool  # type: ignore[import-not-found]
from dagster import Int as _Int
from dagster import String as _String

UNSORTED_REVIEW_INTAKE_DEFAULTS = _unsorted_review_intake_defaults()

SORTED_MEDIA_REGISTRATION_CONFIG_SCHEMA = _config_schema_from_defaults(
    _SORTED_MEDIA_REGISTRATION_DEFAULTS,
    {
        "s3_uri": _String,
        "endpoint_url": _String,
        "max_sets": _Int,
        "sample_limit": _Int,
        "store_root": _String,
        "store_kind": _String,
    },
)

SORTED_MEDIA_METADATA_CONFIG_SCHEMA = _config_schema_from_defaults(
    _SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
    {
        "s3_uri": _String,
        "endpoint_url": _String,
        "sample_limit": _Int,
        "output_path": _String,
        "max_sidecar_bytes": _Int,
        "parse_sidecar_content": _Bool,
        "exclude_derivative_outputs": _Bool,
        "boundary_source": _String,
        "parse_embedded_gps_content": _Bool,
        "max_embedded_gps_files_per_set": _Int,
        "max_embedded_gps_sets": _Int,
        "max_embedded_gps_media_bytes": _Int,
        "embedded_gps_max_points": _Int,
        "embedded_gps_sample_every": _Int,
        "skip_embedded_gps_when_sidecar_points": _Bool,
        "embedded_gps_cache_root": _String,
        "set_report_cache_root": _String,
        "partial_output_root": _String,
        "final_report_root": _String,
        "record_extractor_outputs": _Bool,
        "extractor_local_root": _String,
        "extractor_s3_temp_root": _String,
        "max_extractor_input_bytes": _Int,
        "max_extractor_output_bytes": _Int,
    },
)

UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA = _config_schema_from_defaults(
    UNSORTED_REVIEW_INTAKE_DEFAULTS,
    {
        "s3_uri": _String,
        "endpoint_url": _String,
        "output_path": _String,
        "sorted_prefix": _String,
        "sample_limit": _Int,
        "max_sets": _Int,
        "max_sidecar_bytes": _Int,
        "parse_sidecar_content": _Bool,
        "boundary_source": _String,
        "parse_embedded_gps_content": _Bool,
        "max_embedded_gps_files_per_set": _Int,
        "max_embedded_gps_sets": _Int,
        "max_embedded_gps_media_bytes": _Int,
        "embedded_gps_max_points": _Int,
        "embedded_gps_sample_every": _Int,
        "skip_embedded_gps_when_sidecar_points": _Bool,
        "embedded_gps_cache_root": _String,
        "set_report_cache_root": _String,
        "partial_output_root": _String,
        "processed_copy_report_path": _String,
        "i360_reference_report_path": _String,
        "record_extractor_outputs": _Bool,
        "extractor_local_root": _String,
        "max_extractor_output_bytes": _Int,
    },
)

UNSORTED_REVIEW_TABLE_PARALLEL_DEFAULTS = {
    **UNSORTED_REVIEW_INTAKE_DEFAULTS,
    **_UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS,
}

UNSORTED_REVIEW_TABLE_PARALLEL_CONFIG_SCHEMA = _config_schema_from_defaults(
    UNSORTED_REVIEW_TABLE_PARALLEL_DEFAULTS,
    {
        "s3_uri": _String,
        "endpoint_url": _String,
        "output_path": _String,
        "sorted_prefix": _String,
        "sample_limit": _Int,
        "max_sets": _Int,
        "max_sidecar_bytes": _Int,
        "parse_sidecar_content": _Bool,
        "boundary_source": _String,
        "parse_embedded_gps_content": _Bool,
        "max_embedded_gps_files_per_set": _Int,
        "max_embedded_gps_sets": _Int,
        "max_embedded_gps_media_bytes": _Int,
        "embedded_gps_max_points": _Int,
        "embedded_gps_sample_every": _Int,
        "skip_embedded_gps_when_sidecar_points": _Bool,
        "embedded_gps_cache_root": _String,
        "set_report_cache_root": _String,
        "partial_output_root": _String,
        "processed_copy_report_path": _String,
        "i360_reference_report_path": _String,
        "record_extractor_outputs": _Bool,
        "extractor_local_root": _String,
        "max_extractor_output_bytes": _Int,
        "output_base_path": _String,
        "final_report_root": _String,
    },
)

REVIEWED_COVERAGE_CONFIG_SCHEMA = _config_schema_from_defaults(
    _REVIEWED_COVERAGE_DEFAULTS,
    {
        "manifest_path": _String,
        "output_path": _String,
        "final_report_root": _String,
    },
)

UNSORTED_REVIEW_TABLE_CONFIG_SCHEMA = _config_schema_from_defaults(
    _UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS,
    {"output_base_path": _String},
)

__all__ = [
    "REVIEWED_COVERAGE_CONFIG_SCHEMA",
    "SORTED_MEDIA_METADATA_CONFIG_SCHEMA",
    "SORTED_MEDIA_REGISTRATION_CONFIG_SCHEMA",
    "UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA",
    "UNSORTED_REVIEW_INTAKE_DEFAULTS",
    "UNSORTED_REVIEW_TABLE_PARALLEL_CONFIG_SCHEMA",
    "UNSORTED_REVIEW_TABLE_PARALLEL_DEFAULTS",
    "UNSORTED_REVIEW_TABLE_CONFIG_SCHEMA",
]
