"""Persist audited datasets and derived review records in the local catalog."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ingestion.catalog.catalog_audit import LocalCatalogAudit
from ingestion.catalog.dataset_contracts import DatasetRecord
from ingestion.catalog.dataset_review_policy import dataset_review_reasons
from ingestion.catalog.local_catalog_layout import LocalCatalogLayout
from common.values.time_helpers import utc_now_iso


@dataclass(frozen=True)
class LocalDatasetWriter:
    """Persist validated datasets and operator-review records under one root.

    Attributes:
        layout: Directory contract locating the dataset and review records.
        audit: Direct audit owner for dataset and review mutations.
    """

    layout: LocalCatalogLayout
    audit: LocalCatalogAudit

    def save(self, record: DatasetRecord) -> Path:
        """Write a validated dataset, its registration event, and any review row.

        Args:
            record: Validated dataset to register.

        Returns:
            Path to the persisted dataset JSON file.
        """

        path = self._write_dataset(record, "dataset_registered")
        reasons = dataset_review_reasons(record)
        if reasons:
            self._write_review(record, reasons)
        return path

    def update(self, record: DatasetRecord) -> Path:
        """Persist an updated dataset and append its update event.

        Args:
            record: Validated dataset state replacing the prior record.

        Returns:
            Path to the persisted dataset JSON file.
        """

        return self._write_dataset(record, "dataset_updated")

    def _write_dataset(self, record: DatasetRecord, event_type: str) -> Path:
        """Persist one dataset record and append the matching lifecycle event.

        Args:
            record: Validated dataset state to persist.
            event_type: Registration or update event recorded for the write.

        Returns:
            Path to the persisted dataset JSON file.
        """

        return self.audit.write_event_json(
            self.layout.datasets_dir / f"{record.dataset_id}.json",
            record.to_dict(),
            event_type=event_type,
            dataset_id=record.dataset_id,
            record_type="dataset",
        )

    def _write_review(self, record: DatasetRecord, reasons: list[str]) -> Path:
        """Write or replace the operator-review row derived from a dataset.

        Args:
            record: Dataset requiring operator review.
            reasons: Stable reasons that prevented automatic catalog readiness.

        Returns:
            Path to the persisted review JSON file.
        """

        payload = {
            "dataset_id": record.dataset_id,
            "reasons": reasons,
            "record": record.to_dict(),
            "created_at": utc_now_iso(timespec="seconds"),
        }
        return self.audit.write_event_json(
            self.layout.review_dir / f"{record.dataset_id}.json",
            payload,
            event_type="review_queued",
            dataset_id=record.dataset_id,
            record_type="review",
        )


__all__ = ["LocalDatasetWriter"]
