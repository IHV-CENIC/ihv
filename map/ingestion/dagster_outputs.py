"""File-backed output helpers for map Dagster validation summaries."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def json_report_output(path: str) -> dict[str, Any]:
    """Return a file-backed report output payload without requiring Dagster IO state."""

    report_path = Path(path)
    if not report_path.exists():
        return {
            "output_path": str(report_path),
            "summary": {},
            "missing": True,
        }
    report = json.loads(report_path.read_text(encoding="utf-8"))
    return {
        "output_path": str(report_path),
        "summary": dict(report.get("summary") or {}),
    }


def review_table_output(base_path: str) -> dict[str, Any]:
    """Return a file-backed review-table payload for summary materializations."""

    base = Path(base_path)
    markdown_path = base.with_suffix(".md")
    csv_path = base.with_suffix(".csv")
    json_path = base.with_suffix(".json")
    payload: dict[str, Any] = {
        "markdown_path": str(markdown_path),
        "csv_path": str(csv_path),
        "json_path": str(json_path),
        "summary": {},
        "preview": "",
    }
    if not json_path.exists():
        payload["missing"] = True
        return payload
    table = json.loads(json_path.read_text(encoding="utf-8"))
    payload["summary"] = dict(table.get("summary") or {})
    if markdown_path.exists():
        payload["preview"] = markdown_path.read_text(encoding="utf-8")
    return payload


def sorted_registration_output(store_root: str) -> dict[str, Any]:
    """Summarize the file-backed sorted-registration catalog."""

    root = Path(store_root)
    datasets_dir = root / "catalog" / "datasets"
    review_dir = root / "review_queue"
    registered_count = (
        sum(1 for _ in datasets_dir.glob("*.json")) if datasets_dir.exists() else 0
    )
    review_needed_count = (
        sum(1 for _ in review_dir.glob("*.json")) if review_dir.exists() else 0
    )
    return {
        "store_root": str(root),
        "registered_count": registered_count,
        "review_needed_count": review_needed_count,
        "missing": not root.exists(),
    }
