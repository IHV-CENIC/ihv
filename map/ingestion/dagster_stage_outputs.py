"""Shared Dagster stage-output payload helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping


def report_stage_output(path: Path, report: Mapping[str, Any]) -> dict[str, Any]:
    """Return the stable Dagster output payload for one report stage.

    Args:
        path: Filesystem path where the stage report was written.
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
