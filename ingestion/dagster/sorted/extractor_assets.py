"""Declare the Dagster asset for safe selected-set full-media extractor execution.

The asset owns selected-set execution and report metadata. The shared schema owner converts its
defaults and Dagster types into the decorator configuration.
"""

from __future__ import annotations

from typing import Any

from ingestion.dagster.config.schema import (
    config_schema_from_defaults as _config_schema_from_defaults,
)
from ingestion.dagster.config.schema import (
    runtime_config_from_defaults as _runtime_config_from_defaults,
)
from ingestion.dagster.reports.stage_outputs import report_stage_output as _report_stage_output
from ingestion.dagster.reports.writers import write_configured_report as _write_report
from ingestion.dagster.sorted.extractor_config import (
    SORTED_EXTRACTOR_DEFAULTS as _SORTED_EXTRACTOR_DEFAULTS,
)
from ingestion.dagster.sorted.extractor_resources import (
    sorted_extractor_resource_profile_name as _sorted_extractor_resource_profile_name,
)
from ingestion.sorting.metadata_report.options import (
    MetadataReportOptions as _MetadataReportOptions,
)
from ingestion.sorting.sorted_extractor import (
    build_selected_sorted_extractor_report as _build_extractor_report,
)

from dagster import (  # type: ignore[import-not-found]
    Bool,
    Int,
    MetadataValue,
    Output,
    String,
    asset,
)


@asset(
    group_name="sorted_extractor",
    description=(
        "Select one sorted set, exclude processor outputs, and optionally run local "
        "extractors against temporary S3 downloads."
    ),
    config_schema=_config_schema_from_defaults(
        _SORTED_EXTRACTOR_DEFAULTS,
        {
            "apply_extraction": Bool,
            "endpoint_url": String,
            "extractor_local_root": String,
            "extractor_s3_temp_root": String,
            "extractor_workers": Int,
            "max_extractor_input_bytes": Int,
            "max_extractor_media_files": Int,
            "max_extractor_output_bytes": Int,
            "output_path": String,
            "selected_set_path": String,
            "s3_uri": String,
        },
    ),
)
def map_sorted_extractor(context) -> Any:
    """Write a source-only selected-set extraction report; execute only when enabled.

    Args:
        context: Dagster execution context providing optional asset configuration overrides.

    Yields:
        One Dagster output containing the report path, summary, and extractor metadata.
    """

    config = _runtime_config_from_defaults(
        _SORTED_EXTRACTOR_DEFAULTS,
        context.op_config,
    )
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
        _report_stage_output(path, report),
        metadata={
            "apply_extraction": MetadataValue.bool(bool(config["apply_extraction"])),
            "extractor_execution": MetadataValue.json(execution),
            "kubernetes_resource_profile": _sorted_extractor_resource_profile_name(),
            "report_path": MetadataValue.path(str(path)),
        },
    )


SORTED_EXTRACTOR_ASSETS = (map_sorted_extractor,)

__all__ = ["SORTED_EXTRACTOR_ASSETS"]
