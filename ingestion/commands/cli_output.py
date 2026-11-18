"""Apply stable JSON output policy for map-ingestion CLI commands."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from common.io.json_helpers import write_json


def json_command_result(
    payload: dict[str, Any],
    output: str | None,
) -> dict[str, Any]:
    """Return a payload or write it to the requested JSON output path.

    Args:
        payload: Complete command payload with a top-level ``summary`` when written.
        output: Optional destination path.

    Returns:
        The original payload when ``output`` is absent, otherwise a compact output summary.
    """

    if not output:
        return payload
    path = Path(output)
    write_json(path, payload, create_parents=True, sort_keys=True)
    return {"output": str(path), "summary": payload["summary"]}


def report_command_result(
    report: dict[str, Any],
    output: str | None,
) -> dict[str, Any]:
    """Return a report summary or write the complete report as JSON.

    Args:
        report: Report payload containing stable ``summary`` and ``source`` sections.
        output: Optional destination path.

    Returns:
        A summary/source view when ``output`` is absent, otherwise the written-output result.
    """

    if output:
        return json_command_result(report, output)
    return {"summary": report["summary"], "source": report["source"]}


__all__ = ["json_command_result", "report_command_result"]
