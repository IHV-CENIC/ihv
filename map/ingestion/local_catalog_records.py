"""Persist local dataset records and their related assets and products.

Dataset lifecycle and review queueing share one owner because every review entry is derived
from a validated dataset mutation. Assets and processed products use a separate component so
STAC assembly can read related records without acquiring dataset-write responsibilities.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from map.ingestion.catalog_audit import LocalCatalogAudit
from map.ingestion.dataset_contracts import (
    DatasetRecord,
    dataset_review_reasons,
    validate_dataset_record,
)
from map.ingestion.validation import utc_timestamp
from scripts.json_helpers import load_json_object_if_exists, load_json_records, write_json


@dataclass(frozen=True)
class LocalDatasetCatalog:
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

    def load(self, dataset_id: str) -> DatasetRecord:
        """Load and validate a previously registered dataset.

        Args:
            dataset_id: Stable dataset identifier.

        Returns:
            Validated persisted dataset.

        Raises:
            FileNotFoundError: If the dataset has not been registered.
        """

        path = self.datasets_dir / f"{dataset_id}.json"
        payload = load_json_object_if_exists(path)
        if payload is None:
            raise FileNotFoundError(path)
        return validate_dataset_record(payload)

    def list(self) -> list[DatasetRecord]:
        """Load all registered datasets in stable dataset-ID order.

        Returns:
            Validated datasets, or an empty list before the catalog exists.
        """

        if not self.datasets_dir.exists():
            return []
        return [
            validate_dataset_record(record) for record in load_json_records(self.datasets_dir)
        ]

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


@dataclass(frozen=True)
class LocalRelatedRecordCatalog:
    """Persist and load per-dataset assets and processed products.

    Attributes:
        root: Filesystem catalog root.
        audit: Direct audit owner for related-record mutations.
    """

    root: Path
    audit: LocalCatalogAudit

    @property
    def assets_dir(self) -> Path:
        """Return the local per-dataset asset metadata directory."""

        return self.root / "catalog" / "assets"

    @property
    def products_dir(self) -> Path:
        """Return the local processed-product metadata directory."""

        return self.root / "catalog" / "products"

    def save_asset(self, dataset_id: str, asset: Mapping[str, Any]) -> Path:
        """Persist one dataset asset and append its audit event.

        Args:
            dataset_id: Dataset that owns the asset.
            asset: Asset payload containing ``asset_id``.

        Returns:
            Path to the persisted asset JSON file.
        """

        asset_id = str(asset["asset_id"])
        path = self.assets_dir / dataset_id / f"{asset_id}.json"
        payload = dict(asset)
        previous = load_json_object_if_exists(path)
        write_json(path, payload, create_parents=True, sort_keys=True)
        self.audit.write_event(
            "asset_attached",
            dataset_id,
            payload,
            previous_state=previous,
            record_type="asset",
            record_id=f"{dataset_id}/{asset_id}",
        )
        return path

    def load_assets(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load every asset associated with one dataset.

        Args:
            dataset_id: Dataset whose assets should be loaded.

        Returns:
            Asset payloads in stable filename order.
        """

        return load_json_records(self.assets_dir / dataset_id)

    def save_product(self, dataset_id: str, product: Mapping[str, Any]) -> Path:
        """Persist one processed product and append its audit event.

        Args:
            dataset_id: Dataset that owns the product.
            product: Product payload containing ``product_name``.

        Returns:
            Path to the persisted product JSON file.
        """

        product_name = str(product["product_name"])
        path = self.products_dir / dataset_id / f"{product_name}.json"
        payload = dict(product)
        previous = load_json_object_if_exists(path)
        write_json(path, payload, create_parents=True, sort_keys=True)
        self.audit.write_event(
            "asset_processed",
            dataset_id,
            payload,
            previous_state=previous,
            record_type="product",
            record_id=f"{dataset_id}/{product_name}",
        )
        return path

    def load_products(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load every processed product associated with one dataset.

        Args:
            dataset_id: Dataset whose products should be loaded.

        Returns:
            Product payloads in stable filename order.
        """

        return load_json_records(self.products_dir / dataset_id)


__all__ = ["LocalDatasetCatalog", "LocalRelatedRecordCatalog"]
