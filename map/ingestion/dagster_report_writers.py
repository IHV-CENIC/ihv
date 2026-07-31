"""Coordinate Dagster report configuration, partial paths, and mapping keys.

Generic artifact dispatch belongs to :mod:`map.ingestion.dagster_artifact_io`, while S3
transport belongs to :mod:`map.ingestion.dagster_artifact_s3`. This module keeps only
workflow-facing report configuration and stable per-set partial-report naming.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
from typing import Any, Mapping

import map.ingestion.dagster_artifact_io as _artifact_io
from map.ingestion.s3_paths import is_s3_uri as _is_s3_uri


def positive_int_or_none(value: Any) -> int | None:
    """Convert a Dagster integer config value where zero means unbounded.

    Args:
        value: Raw configured count, including ``None`` or zero for no limit.

    Returns:
        The positive count, or ``None`` when the configured value is zero or unset.
    """

    count = int(value or 0)
    return count if count > 0 else None


def write_configured_report(
    config: Mapping[str, Any],
    output_path_key: str,
    report: dict[str, Any],
) -> tuple[_artifact_io.ArtifactLocation, dict[str, Any]]:
    """Write one report to its configured output path and return the stable pair.

    Args:
        config: Dagster configuration containing the named report output path.
        output_path_key: Configuration key that identifies the output path.
        report: JSON-serializable report payload to persist.

    Returns:
        The resolved local or S3 artifact location and the original report payload.
    """

    location = str(config[output_path_key])
    if _is_s3_uri(location):
        _artifact_io.write_json_report(location, report)
        return location, report
    path = Path(location)
    _artifact_io.write_json_report(path, report)
    return path, report


def partial_report_artifact_path(
    partial_output_root: str | Path,
    run_id: str,
    relative_set_path: str,
) -> _artifact_io.ArtifactLocation:
    """Return the shared artifact path for one per-set partial report.

    Args:
        partial_output_root: Local path or S3 URI where run partials are stored.
        run_id: Dagster run ID used to isolate one fan-out run.
        relative_set_path: Source set path emitted as the dynamic mapping value.

    Returns:
        A local path or S3 URI for the per-set JSON partial report.
    """

    return _artifact_io.join_artifact_uri(
        str(partial_output_root),
        run_id,
        f"{set_mapping_key(relative_set_path)}.json",
    )


def set_mapping_key(relative_set_path: str) -> str:
    """Return a stable Dagster dynamic mapping key for one media set path.

    Args:
        relative_set_path: S3-relative set path to encode for Dagster fan-out.

    Returns:
        A slugged key with a short digest so similar paths remain distinct.
    """

    slug = re.sub(r"[^A-Za-z0-9_]+", "_", relative_set_path.strip("/")).strip("_")
    digest = hashlib.sha1(relative_set_path.encode("utf-8")).hexdigest()[:10]
    return f"set_{slug[:80]}_{digest}"


__all__ = [
    "partial_report_artifact_path",
    "positive_int_or_none",
    "set_mapping_key",
    "write_configured_report",
]
