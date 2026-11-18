"""Read file-backed outputs for map Dagster validation summaries.

These helpers let Dagster summary assets reconstruct compact metadata from
reports and catalog directories without depending on Dagster IO manager state.
They are intentionally read-only and return missing markers when expected
artifacts have not materialized yet. The module's public contract is limited to
the three file-backed output operations below; parser and filesystem imports
remain implementation details.
"""

from __future__ import annotations

from pathlib import Path as _Path
from typing import Any as _Any

from ingestion.dagster.dagster_stage_outputs import report_stage_output as _report_stage_output
from ingestion.catalog.local_catalog_layout import LocalCatalogLayout as _LocalCatalogLayout
from common.io.json_helpers import load_json_object as _load_json_object


def json_report_output(path: str) -> dict[str, _Any]:
    """Return a file-backed JSON report payload.

    Args:
        path: JSON report path to inspect.

    Returns:
        Output payload containing the report path and summary. Missing files
        return an empty summary with ``missing`` set to ``True``.

    Raises:
        OSError: If the report exists but cannot be read.
        json.JSONDecodeError: If the report file is not valid JSON.
        ValueError: If the report is not an object.
    """

    report_path = _Path(path)
    if not report_path.exists():
        return {
            "output_path": str(report_path),
            "summary": {},
            "missing": True,
        }
    report = _load_json_object(report_path)
    return _report_stage_output(report_path, report)


def review_table_output(base_path: str) -> dict[str, _Any]:
    """Return a file-backed review-table payload for summary materializations.

    Args:
        base_path: Review-table output base path without a suffix. The helper
            reads ``.json`` for summary metadata and ``.md`` for preview text
            when available.

    Returns:
        Output payload containing Markdown, CSV, and JSON paths plus summary
        and preview fields. Missing JSON output returns an empty payload with
        ``missing`` set to ``True``.

    Raises:
        OSError: If an existing JSON or Markdown artifact cannot be read.
        json.JSONDecodeError: If the JSON review-table artifact is malformed.
        ValueError: If the review-table JSON is not an object.
    """

    base = _Path(base_path)
    markdown_path = base.with_suffix(".md")
    csv_path = base.with_suffix(".csv")
    json_path = base.with_suffix(".json")
    payload: dict[str, _Any] = {
        "markdown_path": str(markdown_path),
        "csv_path": str(csv_path),
        "json_path": str(json_path),
        "summary": {},
        "preview": "",
    }
    if not json_path.exists():
        payload["missing"] = True
        return payload
    table = _load_json_object(json_path)
    payload["summary"] = dict(table.get("summary") or {})
    if markdown_path.exists():
        payload["preview"] = markdown_path.read_text(encoding="utf-8")
    return payload


def sorted_registration_output(store_root: str) -> dict[str, _Any]:
    """Summarize the file-backed sorted-registration catalog.

    Args:
        store_root: Catalog-store root produced by the sorted-registration job.

    Returns:
        Output payload containing the store root, registered dataset count,
        review-needed count, and whether the root is missing.
    """

    root = _Path(store_root)
    layout = _LocalCatalogLayout(root)
    registered_count = (
        sum(1 for _ in layout.datasets_dir.glob("*.json"))
        if layout.datasets_dir.exists()
        else 0
    )
    review_needed_count = (
        sum(1 for _ in layout.review_dir.glob("*.json")) if layout.review_dir.exists() else 0
    )
    return {
        "store_root": str(root),
        "registered_count": registered_count,
        "review_needed_count": review_needed_count,
        "missing": not root.exists(),
    }


__all__ = ["json_report_output", "review_table_output", "sorted_registration_output"]
