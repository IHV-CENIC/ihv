"""Dagster output helpers for the map production ingestion pipeline.

The module owns the exported production output helpers; guidance, pipeline, stage-payload, and
stage-metadata primitives remain private implementation dependencies.
"""

from __future__ import annotations

from typing import Any, Mapping

from ingestion.dagster.production.guidance import (
    production_pipeline_sequence_markdown as _production_pipeline_sequence_markdown,
)
from ingestion.dagster.production.guidance import (
    production_stage_preview as _production_stage_preview,
)
from ingestion.dagster.production.results import (
    PRODUCTION_STAGE_REPORT_PATH_KEYS as _PRODUCTION_STAGE_REPORT_PATH_KEYS,
)
from ingestion.dagster.production.sequence import (
    production_pipeline_stage as _production_pipeline_stage,
)
from ingestion.dagster.reports.stage_metadata import (
    report_stage_metadata as _report_stage_metadata,
)
from ingestion.dagster.reports.stage_outputs import report_stage_output as _report_stage_output
from ingestion.storage.report_artifacts import ArtifactLocation as _ArtifactLocation

from dagster import MetadataValue, Output  # type: ignore[import-not-found]


def production_pipeline_metadata(asset_name: str) -> dict[str, Any]:
    """Return materialization metadata that identifies a production pipeline stage."""

    return {
        "pipeline_stage": MetadataValue.json(_production_pipeline_stage(asset_name)),
        "pipeline_sequence": MetadataValue.md(_production_pipeline_sequence_markdown()),
    }


def production_stage_metadata(
    asset_name: str,
    output: Mapping[str, Any],
) -> dict[str, Any]:
    """Return common output metadata for a production pipeline report stage.

    Args:
        asset_name: Canonical production asset name used to resolve stage details.
        output: Projected stage output containing ``output_path`` and ``summary``.

    Returns:
        Dagster metadata for the output path, projected summary, preview, and
        pipeline position.
    """

    return {
        **_report_stage_metadata(
            output,
            _production_stage_preview(asset_name, output),
        ),
        **production_pipeline_metadata(asset_name),
    }


def production_stage_output(
    asset_name: str,
    path: _ArtifactLocation,
    report: dict[str, Any],
    *,
    output_extra: dict[str, Any] | None = None,
    metadata_extra: dict[str, Any] | None = None,
) -> Output:
    """Return a Dagster output for a production report stage.

    Args:
        asset_name: Canonical production asset name used to resolve stage details.
        path: Durable report path emitted by the stage.
        report: Report object containing the stage summary.
        output_extra: Optional fields to merge into the projected output payload.
        metadata_extra: Optional fields to merge into the materialization metadata.

    Returns:
        Dagster output carrying the canonical stage payload and materialization
        metadata.
    """

    output = {**_report_stage_output(path, report), **(output_extra or {})}
    metadata = {
        **production_stage_metadata(asset_name, output),
        **(metadata_extra or {}),
    }
    return Output(output, metadata=metadata)


def production_stage_report_path_metadata(
    paths: Mapping[str, Any],
) -> dict[str, Any]:
    """Return Dagster path metadata for final production report outputs."""

    return {
        path_key: MetadataValue.path(str(paths[path_key]))
        for path_key in _PRODUCTION_STAGE_REPORT_PATH_KEYS
    }


__all__ = [
    "production_pipeline_metadata",
    "production_stage_report_path_metadata",
    "production_stage_metadata",
    "production_stage_output",
]
