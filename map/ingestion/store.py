"""Filesystem-backed catalog store for local map ingestion development."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from map.ingestion.contracts import DatasetRecord, utc_timestamp, validate_dataset_record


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

    def save_dataset(self, record: DatasetRecord) -> Path:
        """Write a validated dataset record and append a registration event."""

        path = self.datasets_dir / f"{record.dataset_id}.json"
        _write_json(path, record.to_dict())
        self.write_event("dataset_registered", record.dataset_id, record.to_dict())
        reasons = review_reasons(record)
        if reasons:
            self.write_review(record, reasons)
        return path

    def load_dataset(self, dataset_id: str) -> DatasetRecord:
        """Load and validate a previously registered dataset."""

        path = self.datasets_dir / f"{dataset_id}.json"
        with path.open("r", encoding="utf-8") as handle:
            return validate_dataset_record(json.load(handle))

    def list_datasets(self) -> list[DatasetRecord]:
        """Load all registered datasets in stable dataset-ID order."""

        if not self.datasets_dir.exists():
            return []
        records = []
        for path in sorted(self.datasets_dir.glob("*.json")):
            with path.open("r", encoding="utf-8") as handle:
                records.append(validate_dataset_record(json.load(handle)))
        return records

    def update_dataset(self, record: DatasetRecord) -> Path:
        """Write an updated dataset record without changing its event kind."""

        path = self.datasets_dir / f"{record.dataset_id}.json"
        _write_json(path, record.to_dict())
        self.write_event("dataset_updated", record.dataset_id, record.to_dict())
        return path

    def save_asset(self, dataset_id: str, asset: Mapping[str, Any]) -> Path:
        """Write metadata for an asset associated with a dataset."""

        asset_id = str(asset["asset_id"])
        path = self.assets_dir / dataset_id / f"{asset_id}.json"
        _write_json(path, dict(asset))
        self.write_event("asset_attached", dataset_id, dict(asset))
        return path

    def load_assets(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load metadata for assets associated with a dataset."""

        return _load_json_records(self.assets_dir / dataset_id)

    def save_product(self, dataset_id: str, product: Mapping[str, Any]) -> Path:
        """Write metadata for a processed product associated with a dataset."""

        product_name = str(product["product_name"])
        path = self.products_dir / dataset_id / f"{product_name}.json"
        _write_json(path, dict(product))
        self.write_event("asset_processed", dataset_id, dict(product))
        return path

    def load_products(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load metadata for processed products associated with a dataset."""

        return _load_json_records(self.products_dir / dataset_id)

    def save_stac_collections(self, collections: list[Mapping[str, Any]]) -> list[Path]:
        """Write the local STAC collection JSON files."""

        paths = []
        for collection in collections:
            path = self.stac_collections_dir / f"{collection['id']}.json"
            _write_json(path, collection)
            paths.append(path)
        return paths

    def save_stac_item(self, item: Mapping[str, Any]) -> Path:
        """Write the local STAC item JSON file for a dataset."""

        collection_id = str(item["collection"])
        path = self.stac_items_dir / collection_id / f"{item['id']}.json"
        _write_json(path, item)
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
        _write_json(path, payload)
        self.write_event("review_queued", record.dataset_id, payload)
        return path

    def write_event(
        self,
        event_type: str,
        dataset_id: str,
        payload: Mapping[str, Any],
    ) -> None:
        """Append a JSONL event for ingestion observability."""

        self.event_log_path.parent.mkdir(parents=True, exist_ok=True)
        event = {
            "event_type": event_type,
            "dataset_id": dataset_id,
            "payload": dict(payload),
            "created_at": utc_timestamp(),
        }
        with self.event_log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, sort_keys=True) + "\n")


def review_reasons(record: DatasetRecord) -> list[str]:
    """Return review reasons for incomplete or ambiguous dataset metadata."""

    reasons: list[str] = []
    if record.processing_state == "needs_review":
        reasons.append("processing_state is needs_review")
    if record.asset_class != "sensor_timeseries" and not record.block_id:
        reasons.append("missing block_id for spatial media")
    if record.asset_class != "sensor_timeseries" and record.data.get("bbox") is None:
        reasons.append("missing bbox for spatial media")
    if record.data.get("assignment_confidence") in {"low", "needs_review"}:
        reasons.append("low or review-needed assignment confidence")
    if record.data.get("review_notes"):
        reasons.append("review_notes present")
    return reasons


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(dict(payload), handle, indent=2, sort_keys=True)
        handle.write("\n")


def _load_json_records(directory: Path) -> list[dict[str, Any]]:
    if not directory.exists():
        return []
    records = []
    for path in sorted(directory.glob("*.json")):
        with path.open("r", encoding="utf-8") as handle:
            records.append(dict(json.load(handle)))
    return records
