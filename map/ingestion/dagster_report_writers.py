"""Shared report-writing helpers for map Dagster payload builders."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from scripts.json_helpers import write_json


def positive_int_or_none(value: Any) -> int | None:
    """Convert a Dagster integer config value where zero means unbounded."""

    count = int(value or 0)
    return count if count > 0 else None


def write_configured_report(
    config: Mapping[str, Any],
    output_path_key: str,
    report: dict[str, Any],
) -> tuple[Path, dict[str, Any]]:
    """Write one report to its configured output path and return the stable pair."""

    path = Path(str(config[output_path_key]))
    write_json_report(path, report)
    return path, report


def write_json_report(path: Path, report: Mapping[str, Any]) -> None:
    """Write one report payload as stable JSON, creating parent directories."""

    write_json(path, report, create_parents=True, sort_keys=True)
