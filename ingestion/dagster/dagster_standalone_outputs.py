"""Shared output helpers for standalone Dagster map-ingestion assets.

The module owns the standalone output wrapper; common report-stage payload and metadata
projection remain private dependencies.
"""

from __future__ import annotations

from typing import Any, Mapping

from ingestion.dagster.dagster_artifact_io import ArtifactLocation as _ArtifactLocation

from dagster import Output  # type: ignore[import-not-found]

from ingestion.dagster.dagster_stage_metadata import (
    report_stage_metadata as _report_stage_metadata,
)
from ingestion.dagster.dagster_stage_outputs import report_stage_output as _report_stage_output


def standalone_report_output(
    path: _ArtifactLocation,
    report: Mapping[str, Any],
    preview_markdown: str,
) -> Output:
    """Return a Dagster output for a standalone file-backed report asset.

    Args:
        path: Local path or S3 URI where the report was written.
        report: JSON-serializable report payload containing an optional
            ``summary`` object.
        preview_markdown: Markdown preview attached to the materialization.

    Returns:
        Dagster output containing the compact report stage payload and common
        standalone report metadata.
    """

    output = _report_stage_output(path, report)
    return Output(
        output,
        metadata=_report_stage_metadata(output, preview_markdown),
    )


__all__ = ["standalone_report_output"]
