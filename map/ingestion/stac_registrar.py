"""Register prepared map-ingestion report sets into the STAC catalog.

This module bridges the report-chain JSON payloads into the existing catalog writer. It builds
dataset metadata from ready sorted sets, attaches planned derivative jobs when present, and
records skipped sets without mutating the source report.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from map.ingestion.pipeline import register_dataset
from map.ingestion.report_sets import (
    report_source_bucket,
    skipped_report_set,
)
from map.ingestion.validation import ValidationError
from map.ingestion.stac_dataset_metadata import (
    build_dataset_metadata as _build_dataset_metadata,
    group_derivative_jobs_by_set as _group_derivative_jobs_by_set,
)
from map.ingestion.summary_helpers import sorted_string_counts
from scripts.json_helpers import load_json_object


def register_report_stac_items(
    report: Mapping[str, Any],
    store: Any,
    *,
    report_uri: str | None = None,
    max_sets: int | None = None,
) -> dict[str, Any]:
    """Register ready report sets through the configured catalog store.

    Args:
        report: Prepared map-ingestion report containing sorted sets and optional derivative
            jobs.
        store: Catalog store implementation accepted by `register_dataset`.
        report_uri: Optional source report path or URI to preserve on registered datasets.
        max_sets: Optional cap for smoke tests or bounded operator runs.

    Returns:
        Registration report with registered dataset IDs, skipped set rows, and summary counts.
    """

    bucket = report_source_bucket(report)
    jobs_by_set = _group_derivative_jobs_by_set(report.get("derivative_jobs", []))
    selected = list(report.get("sets", []))
    if max_sets is not None:
        selected = selected[:max_sets]

    registered: list[str] = []
    skipped: list[dict[str, Any]] = []
    for item in selected:
        metadata, reason = _build_dataset_metadata(
            item,
            bucket=bucket,
            jobs_by_set=jobs_by_set,
            report_uri=report_uri,
        )
        if metadata is None:
            skipped.append(_skipped_set(item, reason))
            continue
        try:
            record = register_dataset(metadata, store)
        except ValidationError as exc:
            skipped.append(_skipped_set(item, f"invalid_dataset_record: {exc}"))
            continue
        registered.append(record.dataset_id)

    return {
        "schema_version": 1,
        "source_report": report_uri,
        "summary": {
            "registered_dataset_count": len(registered),
            "selected_set_count": len(selected),
            "skipped_set_count": len(skipped),
            "by_skip_reason": sorted_string_counts(
                str(item.get("reason") or "") for item in skipped
            ),
        },
        "registered_dataset_ids": registered,
        "skipped_sets": skipped,
    }


def register_report_stac_items_from_path(
    report_path: str | Path,
    store: Any,
    *,
    max_sets: int | None = None,
) -> dict[str, Any]:
    """Load a prepared report and register ready sets into the catalog.

    Args:
        report_path: JSON report produced by the map-ingestion report chain.
        store: Catalog store implementation accepted by `register_dataset`.
        max_sets: Optional cap for smoke tests or bounded operator runs.

    Returns:
        Registration report produced from the loaded input report.

    Raises:
        OSError: If the report cannot be read.
        json.JSONDecodeError: If the report is not valid JSON.
        ValueError: If the report is not an object.
    """

    report_file = Path(report_path)
    report = load_json_object(report_file)
    return register_report_stac_items(
        report,
        store,
        report_uri=str(report_file),
        max_sets=max_sets,
    )


def _skipped_set(item: Mapping[str, Any], reason: str) -> dict[str, Any]:
    """Build one skipped-set row for the registration report."""

    return skipped_report_set(item, reason)


__all__ = ["register_report_stac_items", "register_report_stac_items_from_path"]
