"""Dagster config schemas for operator-facing map ingestion assets.

The module owns the exported schemas and defaults; source configuration and schema-building
helpers remain private implementation dependencies.
"""

from __future__ import annotations

from dagster import Bool, Int, String  # type: ignore[import-not-found]

from map.ingestion.dagster_config import (
    SORTED_MEDIA_METADATA_REPORT_DEFAULTS as _SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
    SORTED_MEDIA_REGISTRATION_DEFAULTS as _SORTED_MEDIA_REGISTRATION_DEFAULTS,
)
from map.ingestion.dagster_operational_config import (
    UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS as _UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS,
)
from map.ingestion.dagster_run_config import (
    unsorted_review_intake_defaults as _unsorted_review_intake_defaults,
)
from map.ingestion.dagster_schema import (
    config_schema_from_defaults as _config_schema_from_defaults,
)

UNSORTED_REVIEW_INTAKE_DEFAULTS = _unsorted_review_intake_defaults()

SORTED_MEDIA_REGISTRATION_CONFIG_SCHEMA = _config_schema_from_defaults(
    _SORTED_MEDIA_REGISTRATION_DEFAULTS,
    {
        "s3_uri": String,
        "endpoint_url": String,
        "max_sets": Int,
        "sample_limit": Int,
        "store_root": String,
        "store_kind": String,
    },
)

SORTED_MEDIA_METADATA_CONFIG_SCHEMA = _config_schema_from_defaults(
    _SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
    {
        "s3_uri": String,
        "endpoint_url": String,
        "sample_limit": Int,
        "output_path": String,
        "max_sidecar_bytes": Int,
        "parse_sidecar_content": Bool,
        "block_kml_dir": String,
        "parse_embedded_gps_content": Bool,
        "max_embedded_gps_files_per_set": Int,
        "max_embedded_gps_sets": Int,
        "max_embedded_gps_media_bytes": Int,
        "embedded_gps_max_points": Int,
        "embedded_gps_sample_every": Int,
        "skip_embedded_gps_when_sidecar_points": Bool,
        "embedded_gps_cache_root": String,
        "set_report_cache_root": String,
        "partial_output_root": String,
        "final_report_root": String,
        "record_extractor_outputs": Bool,
        "extractor_local_root": String,
        "max_extractor_output_bytes": Int,
    },
)

UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA = _config_schema_from_defaults(
    UNSORTED_REVIEW_INTAKE_DEFAULTS,
    {
        "s3_uri": String,
        "endpoint_url": String,
        "output_path": String,
        "sorted_prefix": String,
        "sample_limit": Int,
        "max_sets": Int,
        "max_sidecar_bytes": Int,
        "parse_sidecar_content": Bool,
        "block_kml_dir": String,
        "parse_embedded_gps_content": Bool,
        "max_embedded_gps_files_per_set": Int,
        "max_embedded_gps_sets": Int,
        "max_embedded_gps_media_bytes": Int,
        "embedded_gps_max_points": Int,
        "embedded_gps_sample_every": Int,
        "skip_embedded_gps_when_sidecar_points": Bool,
        "embedded_gps_cache_root": String,
        "set_report_cache_root": String,
        "partial_output_root": String,
        "processed_copy_report_path": String,
        "record_extractor_outputs": Bool,
        "extractor_local_root": String,
        "max_extractor_output_bytes": Int,
    },
)

UNSORTED_REVIEW_TABLE_PARALLEL_DEFAULTS = {
    **UNSORTED_REVIEW_INTAKE_DEFAULTS,
    **_UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS,
}

UNSORTED_REVIEW_TABLE_PARALLEL_CONFIG_SCHEMA = _config_schema_from_defaults(
    UNSORTED_REVIEW_TABLE_PARALLEL_DEFAULTS,
    {
        "s3_uri": String,
        "endpoint_url": String,
        "output_path": String,
        "sorted_prefix": String,
        "sample_limit": Int,
        "max_sets": Int,
        "max_sidecar_bytes": Int,
        "parse_sidecar_content": Bool,
        "block_kml_dir": String,
        "parse_embedded_gps_content": Bool,
        "max_embedded_gps_files_per_set": Int,
        "max_embedded_gps_sets": Int,
        "max_embedded_gps_media_bytes": Int,
        "embedded_gps_max_points": Int,
        "embedded_gps_sample_every": Int,
        "skip_embedded_gps_when_sidecar_points": Bool,
        "embedded_gps_cache_root": String,
        "set_report_cache_root": String,
        "partial_output_root": String,
        "processed_copy_report_path": String,
        "record_extractor_outputs": Bool,
        "extractor_local_root": String,
        "max_extractor_output_bytes": Int,
        "output_base_path": String,
        "final_report_root": String,
    },
)

UNSORTED_REVIEW_TABLE_CONFIG_SCHEMA = _config_schema_from_defaults(
    _UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS,
    {"output_base_path": String},
)

__all__ = [
    "SORTED_MEDIA_METADATA_CONFIG_SCHEMA",
    "SORTED_MEDIA_REGISTRATION_CONFIG_SCHEMA",
    "UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA",
    "UNSORTED_REVIEW_INTAKE_DEFAULTS",
    "UNSORTED_REVIEW_TABLE_PARALLEL_CONFIG_SCHEMA",
    "UNSORTED_REVIEW_TABLE_PARALLEL_DEFAULTS",
    "UNSORTED_REVIEW_TABLE_CONFIG_SCHEMA",
]
