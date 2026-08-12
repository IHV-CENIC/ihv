"""Persist audited datasets and derived review records in the local catalog."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from map.ingestion.catalog_audit import LocalCatalogAudit
from map.ingestion.dataset_contracts import DatasetRecord
from map.ingestion.dataset_review_policy import dataset_review_reasons
from map.ingestion.validation import utc_timestamp
from scripts.json_helpers import load_json_object_if_exists, write_json


@dataclass(frozen=True)
class LocalDatasetWriter:
    """Persist validated datasets and operator-review records under one root.

    Attributes:
        root: Filesystem catalog root.
        audit: Direct audit owner for dataset and review mutations.
    """

    root: Path
    audit: LocalCatalogAudit

    @property
    def datasets_dir(self) -> Path:
        """Return the local dataset catalog directory."""

        return self.root / "catalog" / "datasets"

    @property
    def review_dir(self) -> Path:
        """Return the local review-queue directory."""

        return self.root / "review_queue"

    def save(self, record: DatasetRecord) -> Path:
        """Write a validated dataset, its registration event, and any review row.

        Args:
            record: Validated dataset to register.

        Returns:
            Path to the persisted dataset JSON file.
        """

        path = self.datasets_dir / f"{record.dataset_id}.json"
        previous = load_json_object_if_exists(path)
        write_json(path, record.to_dict(), create_parents=True, sort_keys=True)
        self.audit.write_event(
            "dataset_registered",
            record.dataset_id,
            record.to_dict(),
            previous_state=previous,
            record_type="dataset",
            record_id=record.dataset_id,
        )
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

        path = self.datasets_dir / f"{record.dataset_id}.json"
        previous = load_json_object_if_exists(path)
        write_json(path, record.to_dict(), create_parents=True, sort_keys=True)
        self.audit.write_event(
            "dataset_updated",
            record.dataset_id,
            record.to_dict(),
            previous_state=previous,
            record_type="dataset",
            record_id=record.dataset_id,
        )
        return path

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
            "created_at": utc_timestamp(),
        }
        path = self.review_dir / f"{record.dataset_id}.json"
        previous = load_json_object_if_exists(path)
        write_json(path, payload, create_parents=True, sort_keys=True)
        self.audit.write_event(
            "review_queued",
            record.dataset_id,
            payload,
            previous_state=previous,
            record_type="review",
            record_id=record.dataset_id,
        )
        return path


__all__ = ["LocalDatasetWriter"]
