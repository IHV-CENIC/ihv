"""Apply report-driven dataset publish decisions to a catalog store."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from map.ingestion.pipeline import publish_dataset
from map.ingestion.summary_helpers import sorted_string_counts


def apply_publish_report(
    report: Mapping[str, Any],
    store: Any,
    *,
    dataset_ids: Sequence[str] = (),
    catalog_only: bool = False,
    report_uri: str | None = None,
) -> dict[str, Any]:
    """Publish or retain catalog-only datasets selected from a registration report.

    Args:
        report: Registration report payload, usually from ``stac-register``.
        store: Catalog store implementing the ingestion store interface.
        dataset_ids: Optional explicit dataset IDs. Defaults to the report's registered IDs.
        catalog_only: Leave matching datasets in their current state and write an audit event.
        report_uri: Optional source report URI included in audit payloads and output.

    Returns:
        A JSON-serializable publish-service report.
    """

    selected = _selected_dataset_ids(report, dataset_ids)
    published: list[str] = []
    catalog_only_ids: list[str] = []
    skipped: list[dict[str, str]] = []
    for dataset_id in selected:
        if catalog_only:
            try:
                record = store.load_dataset(dataset_id)
            except FileNotFoundError:
                skipped.append(_skipped_dataset(dataset_id, "dataset_not_found"))
                continue
            store.write_event(
                "dataset_catalog_only",
                dataset_id,
                {
                    "dataset_id": dataset_id,
                    "processing_state": record.processing_state,
                    "source_report": report_uri,
                    "visibility": "catalog_only",
                },
                previous_state=record.to_dict(),
                record_type="dataset",
                record_id=dataset_id,
            )
            catalog_only_ids.append(dataset_id)
            continue
        try:
            publish_dataset(store, dataset_id)
        except FileNotFoundError:
            skipped.append(_skipped_dataset(dataset_id, "dataset_not_found"))
            continue
        published.append(dataset_id)

    return {
        "schema_version": 1,
        "source_report": report_uri,
        "mode": "catalog-only" if catalog_only else "publish",
        "summary": {
            "selected_dataset_count": len(selected),
            "published_dataset_count": len(published),
            "catalog_only_dataset_count": len(catalog_only_ids),
            "skipped_dataset_count": len(skipped),
            "by_skip_reason": sorted_string_counts(
                item["reason"] for item in skipped
            ),
        },
        "published_dataset_ids": published,
        "catalog_only_dataset_ids": catalog_only_ids,
        "skipped_datasets": skipped,
    }


def apply_publish_report_from_path(
    report_path: str | Path,
    store: Any,
    *,
    dataset_ids: Sequence[str] = (),
    catalog_only: bool = False,
) -> dict[str, Any]:
    """Load a registration report and apply publish-service decisions."""

    report_file = Path(report_path)
    report = json.loads(report_file.read_text(encoding="utf-8"))
    return apply_publish_report(
        report,
        store,
        dataset_ids=dataset_ids,
        catalog_only=catalog_only,
        report_uri=str(report_file),
    )


def _selected_dataset_ids(
    report: Mapping[str, Any],
    dataset_ids: Sequence[str],
) -> list[str]:
    explicit = [_text(value) for value in dataset_ids if _text(value)]
    if explicit:
        return _stable_unique(explicit)
    return _stable_unique(_text(value) for value in report.get("registered_dataset_ids", []))


def _stable_unique(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    selected: list[str] = []
    for value in values:
        if not value or value in seen:
            continue
        selected.append(value)
        seen.add(value)
    return selected


def _skipped_dataset(dataset_id: str, reason: str) -> dict[str, str]:
    return {"dataset_id": dataset_id, "reason": reason}


def _text(value: object) -> str:
    return str(value).strip() if value is not None else ""
