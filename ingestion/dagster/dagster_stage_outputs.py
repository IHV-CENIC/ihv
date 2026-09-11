"""Shared Dagster stage-output payload helpers."""

from __future__ import annotations

from typing import Any, Mapping

from ingestion.dagster.dagster_artifact_io import ArtifactLocation as _ArtifactLocation


def report_stage_output(path: _ArtifactLocation, report: Mapping[str, Any]) -> dict[str, Any]:
    """Return the stable Dagster output payload for one report stage.

    Args:
        path: Local path or S3 URI where the stage report was written.
        report: JSON-serializable stage report containing an optional
            ``summary`` object.

    Returns:
        Compact Dagster payload with the output path and summary dictionary.
    """

    return {
        "output_path": str(path),
        "summary": dict(report.get("summary") or {}),
    }


__all__ = ["report_stage_output"]
