"""Shared accessors for map-ingestion report identity fields.

Serialized ingestion reports pass set records through intake, organization,
review, derivative, storage, and registration stages. These helpers keep the
stable source metadata, ``set_id``, and ``relative_set_path`` normalization
rules in one place without changing each stage's report schema.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from map.ingestion.value_helpers import stripped_text


def report_set_id(item: Mapping[str, Any]) -> str:
    """Return the normalized set ID from one serialized report set."""

    return stripped_text(item.get("set_id"))


def report_relative_set_path(item: Mapping[str, Any]) -> str:
    """Return the normalized relative path from one serialized report set."""

    return stripped_text(item.get("relative_set_path"))


def report_source(report: Mapping[str, Any]) -> dict[str, Any]:
    """Return a mutable copy of one report's serialized source metadata.

    The report chain keeps source metadata as plain JSON dictionaries. Returning
    a copy lets preview and artifact builders enrich local payloads without
    mutating the original report object.
    """

    return dict(report.get("source") or {})


def report_source_bucket(report: Mapping[str, Any]) -> str:
    """Return the normalized source bucket from one serialized report."""

    return stripped_text(report_source(report).get("bucket"))


def report_set_name(item: Mapping[str, Any]) -> str:
    """Return the terminal path name for one report set's relative path."""

    return Path(report_relative_set_path(item)).name


def report_file_relative_path(item: Mapping[str, Any]) -> str:
    """Return the normalized relative path for one file entry in a report set."""

    return stripped_text(item.get("relative_path") or item.get("file_name"))


def report_sorted_copy_suffix(relative_set_path: str, item: Mapping[str, Any]) -> str:
    """Return the file suffix appended below a sorted-copy destination prefix.

    Args:
        relative_set_path: Relative set root from the owning report set.
        item: File entry with ``relative_path`` or ``file_name`` fields.

    Returns:
        The path below the set root when the file is nested there, otherwise the file basename.
    """

    relative_path = report_file_relative_path(item)
    set_path = relative_set_path.strip("/")
    if set_path and relative_path == set_path:
        return Path(relative_path).name
    prefix = f"{set_path}/" if set_path else ""
    if prefix and relative_path.startswith(prefix):
        return relative_path[len(prefix) :]
    return Path(relative_path).name


def report_review_id(item: Mapping[str, Any]) -> str:
    """Return the stable operator-review ID for one report set."""

    return report_set_id(item) or report_relative_set_path(item) or "unknown"


def report_set_identity(item: Mapping[str, Any]) -> dict[str, str]:
    """Return the stable identity fields shared by report rows."""

    return {
        "relative_set_path": report_relative_set_path(item),
        "set_id": report_set_id(item),
    }


def skipped_report_set(item: Mapping[str, Any], reason: str) -> dict[str, str]:
    """Return one skipped-set row with stable identity fields and reason."""

    return {
        "reason": reason,
        **report_set_identity(item),
    }


__all__ = [
    "report_file_relative_path",
    "report_relative_set_path",
    "report_review_id",
    "report_set_id",
    "report_set_identity",
    "report_set_name",
    "report_sorted_copy_suffix",
    "report_source",
    "report_source_bucket",
    "skipped_report_set",
]
