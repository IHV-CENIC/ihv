"""Load deterministic derivative-generation reports from organized intake JSON."""

from __future__ import annotations

from pathlib import Path

from map.ingestion.derivative_planning import (
    plan_derivatives_for_report as _plan_derivatives_for_report,
)
from scripts.json_helpers import load_json_object


def build_derivative_generation_report(report_path: str | Path) -> dict[str, object]:
    """Load an organized intake report and append derivative job plans.

    Args:
        report_path: JSON asset-organization report to use as derivative-planning input.

    Returns:
        Report with deterministic derivative job plans.

    Raises:
        OSError: If the report cannot be read.
        json.JSONDecodeError: If the report is not valid JSON.
        ValueError: If the report is not an object.
    """

    report = load_json_object(Path(report_path))
    return _plan_derivatives_for_report(report)


__all__ = [
    "build_derivative_generation_report",
]
