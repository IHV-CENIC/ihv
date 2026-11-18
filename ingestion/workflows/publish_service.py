"""Apply report-driven dataset publish decisions to a catalog store.

The helpers in this module bridge STAC registration reports and catalog-store
state transitions. They select registered dataset IDs, publish matching
datasets, or record catalog-only audit events for dry-run/live-catalog review
flows.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ingestion.catalog.catalog_backends import CatalogBackend
from ingestion.workflows.pipeline import publish_dataset
from common.values.summary_values import sorted_string_counts
from common.values.text_values import unique_stripped_texts as _unique_stripped_texts
from common.io.json_helpers import load_json_object


def apply_publish_report(
    report: Mapping[str, Any],
    store: CatalogBackend,
    *,
    dataset_ids: Sequence[str] = (),
    catalog_only: bool = False,
    report_uri: str | None = None,
) -> dict[str, Any]:
    """Publish or retain catalog-only datasets selected from a registration report.

    Missing dataset records are represented as skipped rows in the returned
    report. Other catalog-store or publish-transition failures are allowed to
    propagate so orchestration layers can stop the ingestion run.

    Args:
        report: Registration report payload, usually from ``stac-register``.
        store: Catalog store implementing the ingestion store interface.
        dataset_ids: Optional explicit dataset IDs. Defaults to the
            ``registered_dataset_ids`` field in ``report``.
        catalog_only: Leave matching datasets in their current state and write
            an audit event instead of transitioning them to ``published``.
        report_uri: Optional source report URI included in audit payloads and
            output.

    Returns:
        A JSON-serializable publish-service report with selected, published,
        catalog-only, and skipped dataset IDs plus summary counts.

    Raises:
        Exception: Propagates catalog-store or publish-transition failures other
            than missing dataset records.

    Examples:
        >>> result = apply_publish_report(
        ...     {"registered_dataset_ids": ["drone-rgb-20260318-p"]},
        ...     store,
        ...     report_uri="tmp/stac-registration-report.json",
        ... )
        >>> result["mode"]
        'publish'
    """

    selected = _selected_dataset_ids(report, dataset_ids)
    if catalog_only:
        catalog_only_ids, skipped = _retain_catalog_only(
            store, selected, report_uri=report_uri
        )
        published: list[str] = []
    else:
        published, skipped = _publish_selected(store, selected)
        catalog_only_ids = []

    return {
        "schema_version": 1,
        "source_report": report_uri,
        "mode": "catalog-only" if catalog_only else "publish",
        "summary": {
            "selected_dataset_count": len(selected),
            "published_dataset_count": len(published),
            "catalog_only_dataset_count": len(catalog_only_ids),
            "skipped_dataset_count": len(skipped),
            "by_skip_reason": sorted_string_counts(item["reason"] for item in skipped),
        },
        "published_dataset_ids": published,
        "catalog_only_dataset_ids": catalog_only_ids,
        "skipped_datasets": skipped,
    }


def _retain_catalog_only(
    store: CatalogBackend,
    selected: Sequence[str],
    *,
    report_uri: str | None,
) -> tuple[list[str], list[dict[str, str]]]:
    """Record a catalog-only audit event for each dataset, changing no state.

    The dataset keeps its current processing state, so the audit event is the only
    evidence that the run considered it. A dataset the catalog no longer holds is
    reported as skipped rather than failing the run.

    Args:
        store: Catalog store implementing the ingestion store interface.
        selected: Dataset IDs the report selected.
        report_uri: Source report URI recorded in the audit payload.

    Returns:
        The retained dataset IDs and the skipped rows.
    """

    retained: list[str] = []
    skipped: list[dict[str, str]] = []
    for dataset_id in selected:
        try:
            record = store.dataset_queries.load(dataset_id)
        except FileNotFoundError:
            skipped.append(_skipped_dataset(dataset_id, "dataset_not_found"))
            continue
        store.audit.write_event(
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
        retained.append(dataset_id)
    return retained, skipped


def _publish_selected(
    store: CatalogBackend,
    selected: Sequence[str],
) -> tuple[list[str], list[dict[str, str]]]:
    """Transition each selected dataset to published.

    A dataset the catalog no longer holds is reported as skipped rather than failing
    the run. Every other transition failure propagates, so an orchestration layer can
    stop the ingestion run.

    Args:
        store: Catalog store implementing the ingestion store interface.
        selected: Dataset IDs the report selected.

    Returns:
        The published dataset IDs and the skipped rows.
    """

    published: list[str] = []
    skipped: list[dict[str, str]] = []
    for dataset_id in selected:
        try:
            publish_dataset(store, dataset_id)
        except FileNotFoundError:
            skipped.append(_skipped_dataset(dataset_id, "dataset_not_found"))
            continue
        published.append(dataset_id)
    return published, skipped


def apply_publish_report_from_path(
    report_path: str | Path,
    store: CatalogBackend,
    *,
    dataset_ids: Sequence[str] = (),
    catalog_only: bool = False,
) -> dict[str, Any]:
    """Load a registration report file and apply publish-service decisions.

    Args:
        report_path: JSON registration-report path containing
            ``registered_dataset_ids``.
        store: Catalog store implementing the ingestion store interface.
        dataset_ids: Optional explicit dataset IDs that override report
            selection.
        catalog_only: Leave selected datasets registered and write catalog-only
            audit events.

    Returns:
        A JSON-serializable publish-service report.

    Raises:
        OSError: If the report file cannot be read.
        json.JSONDecodeError: If the report file is not valid JSON.
        ValueError: If the report is not an object.
        Exception: Propagates catalog-store or publish-transition failures other
            than missing dataset records.
    """

    report_file = Path(report_path)
    report = load_json_object(report_file)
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
    """Return explicit dataset IDs or report-registered IDs in stable order."""

    explicit = _unique_stripped_texts(dataset_ids)
    if explicit:
        return explicit
    return _unique_stripped_texts(report.get("registered_dataset_ids", []))


def _skipped_dataset(dataset_id: str, reason: str) -> dict[str, str]:
    """Build a skipped-dataset row for the publish-service report."""

    return {"dataset_id": dataset_id, "reason": reason}
