"""Shared output helpers for standalone Dagster map-ingestion assets.

The module owns the standalone output wrapper; common report-stage serialization remains a
private dependency.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from dagster import MetadataValue, Output  # type: ignore[import-not-found]

from map.ingestion.dagster_stage_outputs import report_stage_output as _report_stage_output


def standalone_report_output(
    path: Path,
    report: Mapping[str, Any],
    preview_markdown: str,
) -> Output:
    """Return a Dagster output for a standalone file-backed report asset.

    Args:
        path: Filesystem path where the report was written.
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
        metadata={
            "output_path": MetadataValue.path(str(output["output_path"])),
            "summary": MetadataValue.json(output["summary"]),
            "preview": MetadataValue.md(preview_markdown),
        },
    )


__all__ = ["standalone_report_output"]
