"""Project canonical report-stage outputs into shared Dagster metadata.

Pure path and summary payload shaping remains in
:mod:`ingestion.dagster.reports.stage_outputs` so workflow helpers can reuse it without
importing Dagster. This module owns only the materialization metadata common to
report-producing Dagster assets and operations.
"""

from __future__ import annotations

from collections.abc import Mapping as _Mapping
from typing import Any as _Any

from dagster import MetadataValue as _MetadataValue  # type: ignore[import-not-found]


def report_stage_metadata(
    output: _Mapping[str, _Any],
    preview_markdown: str,
) -> dict[str, _Any]:
    """Return the common metadata for a canonical report-stage output.

    Args:
        output: Projected stage output containing ``output_path`` and ``summary``.
        preview_markdown: Markdown preview of the report's operator-facing contents.

    Returns:
        Dagster metadata for the report path, projected summary, and preview.

    Raises:
        KeyError: If ``output`` omits ``output_path`` or ``summary``.
    """

    return {
        "output_path": _MetadataValue.path(str(output["output_path"])),
        "summary": _MetadataValue.json(output["summary"]),
        "preview": _MetadataValue.md(preview_markdown),
    }


__all__ = ["report_stage_metadata"]
