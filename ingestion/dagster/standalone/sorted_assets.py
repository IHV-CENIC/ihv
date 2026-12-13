"""Standalone sorted-media Dagster assets for map ingestion.

The module exposes only sorted-media asset declarations. Report builders and configuration
schemas, previews, and output adapters remain private implementation dependencies.
"""

from __future__ import annotations

from typing import Any

from ingestion.dagster.config.schema import (
    runtime_config_from_defaults as _runtime_config_from_defaults,
)
from ingestion.dagster.reports.asset_payloads import (
    sorted_metadata_report_output as _sorted_metadata_report_output,
)
from ingestion.dagster.reports.media_report_previews import (
    sorted_media_metadata_preview as _sorted_media_metadata_preview,
)
from ingestion.dagster.review.operator_schemas import (
    SORTED_MEDIA_METADATA_CONFIG_SCHEMA as _SORTED_MEDIA_METADATA_CONFIG_SCHEMA,
)
from ingestion.dagster.review.operator_schemas import (
    SORTED_MEDIA_REGISTRATION_CONFIG_SCHEMA as _SORTED_MEDIA_REGISTRATION_CONFIG_SCHEMA,
)
from ingestion.dagster.sorted.media_defaults import (
    SORTED_MEDIA_METADATA_REPORT_DEFAULTS as _SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
)
from ingestion.dagster.sorted.media_defaults import (
    SORTED_MEDIA_REGISTRATION_DEFAULTS as _SORTED_MEDIA_REGISTRATION_DEFAULTS,
)
from ingestion.dagster.sorted.media_defaults import (
    sorted_media_store_root_default as _sorted_media_store_root_default,
)
from ingestion.dagster.sorted.registration import (
    sorted_registration_summary as _sorted_registration_summary,
)
from ingestion.dagster.sorted.registration_preview import (
    sorted_media_registration_preview as _sorted_media_registration_preview,
)
from ingestion.dagster.standalone.outputs import (
    standalone_report_output as _standalone_report_output,
)

from dagster import MetadataValue, Output, asset  # type: ignore[import-not-found]


@asset(
    group_name="standalone_sorted_media",
    description=(
        "STANDALONE: register discovered sorted-media sets into a validation or "
        "selected catalog store."
    ),
    config_schema=_SORTED_MEDIA_REGISTRATION_CONFIG_SCHEMA,
)
def standalone_sorted_media_registration(context) -> Any:
    """Batch-register discovered sorted S3 media sets.

    Args:
        context: Dagster execution context providing registration configuration overrides.

    Yields:
        One registration summary with count, store, and Markdown preview metadata.
    """

    config = _runtime_config_from_defaults(
        _SORTED_MEDIA_REGISTRATION_DEFAULTS,
        context.op_config,
    )
    summary = _sorted_registration_summary(
        config,
        default_store_root=_sorted_media_store_root_default(),
    )
    yield Output(
        summary,
        metadata={
            "summary": MetadataValue.json(
                {
                    "selected_set_count": summary["selected_set_count"],
                    "registered_count": summary["registered_count"],
                    "review_needed_count": summary["review_needed_count"],
                    "store_root": summary["store_root"],
                    "store_kind": summary["store_kind"],
                }
            ),
            "preview": MetadataValue.md(_sorted_media_registration_preview(summary)),
        },
    )


@asset(
    group_name="standalone_sorted_media",
    description="STANDALONE: refresh the sorted-media file inventory report.",
    config_schema=_SORTED_MEDIA_METADATA_CONFIG_SCHEMA,
)
def standalone_sorted_media_metadata_report(context) -> Any:
    """Write a fresh all-file sorted-media metadata report.

    Args:
        context: Dagster execution context providing metadata-report configuration overrides.

    Yields:
        One standalone report output with the report path, summary, and Markdown preview.
    """

    config = _runtime_config_from_defaults(
        _SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
        context.op_config,
    )
    path, report = _sorted_metadata_report_output(config)
    yield _standalone_report_output(
        path,
        report,
        _sorted_media_metadata_preview(report),
    )


__all__ = [
    "standalone_sorted_media_metadata_report",
    "standalone_sorted_media_registration",
]
