"""Standalone sorted-media Dagster assets for map ingestion."""

from __future__ import annotations

from typing import Any

from dagster import MetadataValue, Output, asset  # type: ignore[import-not-found]

from map.ingestion.dagster_asset_payloads import sorted_metadata_report_output
from map.ingestion.dagster_config import (
    SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
    SORTED_MEDIA_REGISTRATION_DEFAULTS,
)
from map.ingestion.dagster_env import store_root_default
from map.ingestion.dagster_operator_schemas import (
    SORTED_MEDIA_METADATA_CONFIG_SCHEMA,
    SORTED_MEDIA_REGISTRATION_CONFIG_SCHEMA,
)
from map.ingestion.dagster_previews import (
    sorted_media_metadata_preview,
    sorted_media_registration_preview,
)
from map.ingestion.dagster_sorted_registration import sorted_registration_summary
from map.ingestion.dagster_standalone_outputs import standalone_report_output


@asset(
    group_name="standalone_sorted_media",
    description=(
        "STANDALONE: register discovered sorted-media sets into a validation or "
        "selected catalog store."
    ),
    config_schema=SORTED_MEDIA_REGISTRATION_CONFIG_SCHEMA,
)
def standalone_sorted_media_registration(context) -> Any:
    """Batch-register discovered sorted S3 media sets."""

    config = {**SORTED_MEDIA_REGISTRATION_DEFAULTS, **dict(context.op_config)}
    summary = sorted_registration_summary(
        config,
        default_store_root=store_root_default(),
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
            "preview": MetadataValue.md(sorted_media_registration_preview(summary)),
        },
    )


@asset(
    group_name="standalone_sorted_media",
    description="STANDALONE: refresh the sorted-media file inventory report.",
    config_schema=SORTED_MEDIA_METADATA_CONFIG_SCHEMA,
)
def standalone_sorted_media_metadata_report(context) -> Any:
    """Write a fresh all-file sorted-media metadata report."""

    config = {**SORTED_MEDIA_METADATA_REPORT_DEFAULTS, **dict(context.op_config)}
    path, report = sorted_metadata_report_output(config)
    yield standalone_report_output(
        path,
        report,
        sorted_media_metadata_preview(report),
    )


__all__ = [
    "standalone_sorted_media_metadata_report",
    "standalone_sorted_media_registration",
]
