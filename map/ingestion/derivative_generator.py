"""Load deterministic derivative-generation reports from organized intake JSON."""

from __future__ import annotations

import json
from pathlib import Path

from map.ingestion.derivative_planning import (
    plan_derivatives_for_report as _plan_derivatives_for_report,
)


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


__all__ = [
    "build_derivative_generation_report",
]
