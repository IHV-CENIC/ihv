"""Filesystem-backed catalog store for local map ingestion development."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from map.ingestion.contracts import DatasetRecord, utc_timestamp, validate_dataset_record
from scripts.json_helpers import load_json_object_if_exists, load_json_records, write_json
from map.ingestion.store_support import (
    review_reasons,
    write_audit_record as append_audit_record,
    write_event_record as append_event_record,
)


@dataclass(frozen=True)
class CatalogStore:
    """Local catalog, event-log, and review-queue writer.

    This store intentionally uses JSON files so tests and local development can validate the
    ingestion contract before the same operations are wired to S3, PostGIS, and pgSTAC clients.
    """

    root: Path

    @classmethod
    def from_path(cls, path: str | Path) -> "CatalogStore":
        """Create a store rooted at a local directory."""

        return cls(Path(path))

    @property
    def datasets_dir(self) -> Path:
        """Return the local dataset catalog directory."""

        return self.root / "catalog" / "datasets"

    @property
    def assets_dir(self) -> Path:
        """Return the local per-dataset asset metadata directory."""

        return self.root / "catalog" / "assets"

    @property
    def products_dir(self) -> Path:
        """Return the local processed-product metadata directory."""

        return self.root / "catalog" / "products"

    @property
    def stac_collections_dir(self) -> Path:
        """Return the local STAC collections directory."""

        return self.root / "catalog" / "stac" / "collections"

    @property
    def stac_items_dir(self) -> Path:
        """Return the local STAC items directory."""

        return self.root / "catalog" / "stac" / "items"

    @property
    def review_dir(self) -> Path:
        """Return the local review-queue directory."""

        return self.root / "review_queue"

    @property
    def event_log_path(self) -> Path:
        """Return the ingestion JSONL event log path."""

        return self.root / "logs" / "ingestion_events.jsonl"

    @property
    def audit_log_path(self) -> Path:
        """Return the catalog-wide audit JSONL path."""

        return self.root / "logs" / "catalog_audit.jsonl"

    @property
    def history_dir(self) -> Path:
        """Return the per-record catalog history directory."""

        return self.root / "catalog" / "history"

    def save_dataset(self, record: DatasetRecord) -> Path:
        """Write a validated dataset record and append a registration event."""

        path = self.datasets_dir / f"{record.dataset_id}.json"
        previous = load_json_object_if_exists(path)
        write_json(path, record.to_dict(), create_parents=True, sort_keys=True)
        self.write_event(
            "dataset_registered",
            record.dataset_id,
            record.to_dict(),
            previous_state=previous,
            record_type="dataset",
            record_id=record.dataset_id,
        )
        reasons = review_reasons(record)
        if reasons:
            self.write_review(record, reasons)
        return path

    def load_dataset(self, dataset_id: str) -> DatasetRecord:
        """Load and validate a previously registered dataset."""

        path = self.datasets_dir / f"{dataset_id}.json"
        payload = load_json_object_if_exists(path)
        if payload is None:
            raise FileNotFoundError(path)
        return validate_dataset_record(payload)

    def list_datasets(self) -> list[DatasetRecord]:
        """Load all registered datasets in stable dataset-ID order."""

        if not self.datasets_dir.exists():
            return []
        return [
            validate_dataset_record(record)
            for record in load_json_records(self.datasets_dir)
        ]

    def update_dataset(self, record: DatasetRecord) -> Path:
        """Write an updated dataset record without changing its event kind."""

        path = self.datasets_dir / f"{record.dataset_id}.json"
        previous = load_json_object_if_exists(path)
        write_json(path, record.to_dict(), create_parents=True, sort_keys=True)
        self.write_event(
            "dataset_updated",
            record.dataset_id,
            record.to_dict(),
            previous_state=previous,
            record_type="dataset",
            record_id=record.dataset_id,
        )
        return path

    def save_asset(self, dataset_id: str, asset: Mapping[str, Any]) -> Path:
        """Write metadata for an asset associated with a dataset."""

        asset_id = str(asset["asset_id"])
        path = self.assets_dir / dataset_id / f"{asset_id}.json"
        payload = dict(asset)
        previous = load_json_object_if_exists(path)
        write_json(path, payload, create_parents=True, sort_keys=True)
        self.write_event(
            "asset_attached",
            dataset_id,
            payload,
            previous_state=previous,
            record_type="asset",
            record_id=f"{dataset_id}/{asset_id}",
        )
        return path

    def load_assets(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load metadata for assets associated with a dataset."""

        return load_json_records(self.assets_dir / dataset_id)

    def save_product(self, dataset_id: str, product: Mapping[str, Any]) -> Path:
        """Write metadata for a processed product associated with a dataset."""

        product_name = str(product["product_name"])
        path = self.products_dir / dataset_id / f"{product_name}.json"
        payload = dict(product)
        previous = load_json_object_if_exists(path)
        write_json(path, payload, create_parents=True, sort_keys=True)
        self.write_event(
            "asset_processed",
            dataset_id,
            payload,
            previous_state=previous,
            record_type="product",
            record_id=f"{dataset_id}/{product_name}",
        )
        return path

    def load_products(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load metadata for processed products associated with a dataset."""

        return load_json_records(self.products_dir / dataset_id)

    def save_stac_collections(self, collections: Sequence[Mapping[str, Any]]) -> list[Path]:
        """Write the local STAC collection JSON files."""

        paths = []
        for collection in collections:
            path = self.stac_collections_dir / f"{collection['id']}.json"
            payload = dict(collection)
            previous = load_json_object_if_exists(path)
            write_json(path, collection, create_parents=True, sort_keys=True)
            self.write_audit_record(
                "stac_collection",
                str(collection["id"]),
                "stac_collection_saved",
                payload,
                previous_state=previous,
            )
            paths.append(path)
        return paths

    def save_stac_item(self, item: Mapping[str, Any]) -> Path:
        """Write the local STAC item JSON file for a dataset."""

        collection_id = str(item["collection"])
        path = self.stac_items_dir / collection_id / f"{item['id']}.json"
        payload = dict(item)
        previous = load_json_object_if_exists(path)
        write_json(path, payload, create_parents=True, sort_keys=True)
        self.write_audit_record(
            "stac_item",
            str(item["id"]),
            "stac_item_saved",
            payload,
            previous_state=previous,
        )
        return path

    def write_review(self, record: DatasetRecord, reasons: list[str]) -> Path:
        """Write or replace the review-queue record for a dataset."""

        payload = {
            "dataset_id": record.dataset_id,
            "reasons": reasons,
            "record": record.to_dict(),
            "created_at": utc_timestamp(),
        }
        path = self.review_dir / f"{record.dataset_id}.json"
        previous = load_json_object_if_exists(path)
        write_json(path, payload, create_parents=True, sort_keys=True)
        self.write_event(
            "review_queued",
            record.dataset_id,
            payload,
            previous_state=previous,
            record_type="review",
            record_id=record.dataset_id,
        )
        return path

    def write_event(
        self,
        event_type: str,
        dataset_id: str,
        payload: Mapping[str, Any],
        *,
        previous_state: Mapping[str, Any] | None = None,
        record_type: str = "dataset",
        record_id: str | None = None,
    ) -> None:
        """Append a JSONL event for ingestion observability."""

        append_event_record(
            event_log_path=self.event_log_path,
            audit_log_path=self.audit_log_path,
            history_dir=self.history_dir,
            event_type=event_type,
            dataset_id=dataset_id,
            payload=payload,
            previous_state=previous_state,
            record_type=record_type,
            record_id=record_id,
        )

    def write_audit_record(
        self,
        record_type: str,
        record_id: str,
        action: str,
        new_state: Mapping[str, Any],
        *,
        previous_state: Mapping[str, Any] | None = None,
        created_at: str | None = None,
    ) -> None:
        """Append catalog audit history globally and for one logical record."""

        append_audit_record(
            audit_log_path=self.audit_log_path,
            history_dir=self.history_dir,
            record_type=record_type,
            record_id=record_id,
            action=action,
            new_state=new_state,
            previous_state=previous_state,
            created_at=created_at,
        )


def catalog_store_from_settings(
    *,
    store_kind: str | None,
    store_root: str | Path,
) -> Any:
    """Build the selected catalog backend from simple settings."""

    if str(store_kind or "local").strip().lower() == "live":
        from map.ingestion.live_catalog import LiveCatalogStore

        store = LiveCatalogStore.from_env()
        store.initialize()
        return store
    return CatalogStore.from_path(store_root)


def catalog_store_from_config(
    config: Mapping[str, Any],
    default_root: str | Path,
) -> Any:
    """Build the selected catalog backend from a Dagster-style config mapping."""

    return catalog_store_from_settings(
        store_kind=str(config.get("store_kind") or "local"),
        store_root=config.get("store_root") or default_root,
    )
