"""Load and write deterministic derivative-generation reports."""

from __future__ import annotations

import json
from pathlib import Path

from map.ingestion.derivative_planning import (
    plan_derivatives_for_report as _plan_derivatives_for_report,
)
from scripts.json_helpers import write_json


def build_derivative_generation_report(report_path: str | Path) -> dict[str, object]:
    """Load an organized intake report and append derivative job plans.

    Args:
        report_path: JSON asset-organization report to use as derivative-planning input.

    Returns:
        Report with deterministic derivative job plans.

    Raises:
        OSError: If the report cannot be read.
        json.JSONDecodeError: If the report is not valid JSON.
    """

    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    return _plan_derivatives_for_report(report)


def write_derivative_generation_report(
    report_path: str | Path,
    output_path: str | Path,
) -> Path:
    """Write a derivative-generation report for a prepared intake report.

    Args:
        report_path: JSON asset-organization report to use as derivative-planning input.
        output_path: Destination for the derivative-generation report JSON.

    Returns:
        Path to the written derivative-generation report.

    Raises:
        OSError: If the input cannot be read or the output cannot be written.
        json.JSONDecodeError: If the input report is not valid JSON.
    """

    output = Path(output_path)
    report = build_derivative_generation_report(report_path)
    write_json(output, report, create_parents=True, sort_keys=True)
    return output


__all__ = [
    "build_derivative_generation_report",
    "write_derivative_generation_report",
]
