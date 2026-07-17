"""Dagster asset for safe selected-set full-media extractor execution."""

from __future__ import annotations

from typing import Any

from dagster import (  # type: ignore[import-not-found]
    Bool,
    Field,
    Int,
    MetadataValue,
    Output,
    String,
    asset,
)

from map.ingestion.dagster_report_writers import write_configured_report as _write_report
from map.ingestion.dagster_sorted_extractor_config import (
    SORTED_EXTRACTOR_DEFAULTS as _SORTED_EXTRACTOR_DEFAULTS,
)
from map.ingestion.dagster_sorted_extractor_resources import (
    sorted_extractor_resource_profile_name as _sorted_extractor_resource_profile_name,
)
from map.ingestion.metadata_report_options import (
    MetadataReportOptions as _MetadataReportOptions,
)
from map.ingestion.sorted_extractor import (
    build_selected_sorted_extractor_report as _build_extractor_report,
)


def _config_field(name: str, dagster_type: type) -> Field:
    """Return one Dagster config field with its environment-backed default."""

    return Field(dagster_type, default_value=_SORTED_EXTRACTOR_DEFAULTS[name])


@asset(
    group_name="sorted_extractor",
    description=(
        "Select one sorted set, exclude processor outputs, and optionally run local "
        "extractors against temporary S3 downloads."
    ),
    config_schema={
        "apply_extraction": _config_field("apply_extraction", Bool),
        "endpoint_url": _config_field("endpoint_url", String),
        "extractor_local_root": _config_field("extractor_local_root", String),
        "extractor_s3_temp_root": _config_field("extractor_s3_temp_root", String),
        "extractor_workers": _config_field("extractor_workers", Int),
        "max_extractor_input_bytes": _config_field("max_extractor_input_bytes", Int),
        "max_extractor_media_files": _config_field("max_extractor_media_files", Int),
        "max_extractor_output_bytes": _config_field("max_extractor_output_bytes", Int),
        "output_path": _config_field("output_path", String),
        "selected_set_path": _config_field("selected_set_path", String),
        "s3_uri": _config_field("s3_uri", String),
    },
)
def map_sorted_extractor(context) -> Any:
    """Write a source-only selected-set extraction report; execute only when enabled."""

    config = {**_SORTED_EXTRACTOR_DEFAULTS, **dict(context.op_config)}
    report = _build_extractor_report(
        config["selected_set_path"],
        _MetadataReportOptions(
            uri=config["s3_uri"],
            endpoint_url=config["endpoint_url"] or None,
            record_extractor_outputs=bool(config["apply_extraction"]),
            extractor_local_root=config["extractor_local_root"] or None,
            extractor_s3_temp_root=config["extractor_s3_temp_root"] or None,
            extractor_workers=int(config["extractor_workers"]),
            max_extractor_input_bytes=int(config["max_extractor_input_bytes"]),
            max_extractor_media_files=int(config["max_extractor_media_files"]),
            max_extractor_output_bytes=int(config["max_extractor_output_bytes"]),
            parse_sidecar_content=False,
            parse_embedded_gps_content=False,
            set_report_cache_root=None,
        ),
    )
    path, _ = _write_report(config, "output_path", report)
    execution = dict(report.get("extractor_execution") or {})
    yield Output(
        {"output_path": str(path), "summary": dict(report.get("summary") or {})},
        metadata={
            "apply_extraction": MetadataValue.bool(bool(config["apply_extraction"])),
            "extractor_execution": MetadataValue.json(execution),
            "kubernetes_resource_profile": _sorted_extractor_resource_profile_name(),
            "report_path": MetadataValue.path(str(path)),
        },
    )


SORTED_EXTRACTOR_ASSETS = (map_sorted_extractor,)

__all__ = ["SORTED_EXTRACTOR_ASSETS"]
