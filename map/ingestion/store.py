"""Filesystem-backed catalog store for local map ingestion development."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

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
        previous = _read_json(path)
        _write_json(path, record.to_dict())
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
        previous = _read_json(path)
        _write_json(path, record.to_dict())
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
        previous = _read_json(path)
        _write_json(path, payload)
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

        return _load_json_records(self.assets_dir / dataset_id)

    def save_product(self, dataset_id: str, product: Mapping[str, Any]) -> Path:
        """Write metadata for a processed product associated with a dataset."""

        product_name = str(product["product_name"])
        path = self.products_dir / dataset_id / f"{product_name}.json"
        payload = dict(product)
        previous = _read_json(path)
        _write_json(path, payload)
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

        return _load_json_records(self.products_dir / dataset_id)

    def save_stac_collections(self, collections: Sequence[Mapping[str, Any]]) -> list[Path]:
        """Write the local STAC collection JSON files."""

        paths = []
        for collection in collections:
            path = self.stac_collections_dir / f"{collection['id']}.json"
            payload = dict(collection)
            previous = _read_json(path)
            _write_json(path, collection)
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
        previous = _read_json(path)
        _write_json(path, payload)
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
        previous = _read_json(path)
        _write_json(path, payload)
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

        self.event_log_path.parent.mkdir(parents=True, exist_ok=True)
        created_at = utc_timestamp()
        event = {
            "event_type": event_type,
            "dataset_id": dataset_id,
            "payload": dict(payload),
            "previous_state": dict(previous_state) if previous_state is not None else None,
            "record_id": record_id or dataset_id,
            "record_type": record_type,
            "source": _change_source(),
            "created_at": created_at,
            "updated_at": created_at,
        }
        with self.event_log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, sort_keys=True) + "\n")
        self.write_audit_record(
            record_type,
            record_id or dataset_id,
            event_type,
            payload,
            previous_state=previous_state,
            created_at=created_at,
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

        timestamp = created_at or utc_timestamp()
        audit_event = {
            "action": action,
            "created_at": timestamp,
            "new_state": dict(new_state),
            "previous_state": dict(previous_state) if previous_state is not None else None,
            "record_id": record_id,
            "record_type": record_type,
            "source": _change_source(),
            "updated_at": timestamp,
        }
        self.audit_log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.audit_log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(audit_event, sort_keys=True) + "\n")
        history_name = f"{_safe_history_name(record_id)}.jsonl"
        history_path = self.history_dir / record_type / history_name
        history_path.parent.mkdir(parents=True, exist_ok=True)
        with history_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(audit_event, sort_keys=True) + "\n")


def review_reasons(record: DatasetRecord) -> list[str]:
    """Return review reasons for incomplete or ambiguous dataset metadata.

    Args:
        record: Validated dataset record to inspect for missing or review-worthy fields.

    Returns:
        Human-readable reasons explaining why the dataset should remain in the review queue.
    """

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
    """Serialize a mapping to JSON, creating parent directories as needed.

    Args:
        path: Destination JSON file path.
        payload: Mapping to serialize.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(dict(payload), handle, indent=2, sort_keys=True)
        handle.write("\n")


def _read_json(path: Path) -> dict[str, Any] | None:
    """Load a JSON object from disk when the file exists.

    Args:
        path: JSON file path to read.

    Returns:
        The decoded JSON object, or ``None`` when the file is absent.
    """

    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as handle:
        return dict(json.load(handle))


def _load_json_records(directory: Path) -> list[dict[str, Any]]:
    """Load all JSON records from a directory in stable filename order.

    Args:
        directory: Directory containing ``*.json`` records.

    Returns:
        Decoded JSON objects from the directory, or an empty list when it does not exist.
    """

    if not directory.exists():
        return []
    records = []
    for path in sorted(directory.glob("*.json")):
        with path.open("r", encoding="utf-8") as handle:
            records.append(dict(json.load(handle)))
    return records


def _change_source() -> str:
    """Return the audit ``change_source`` label for catalog mutations.

    Returns:
        The configured change-source label, defaulting to ``local_catalog_store``.
    """

    return os.environ.get("MAP_INGESTION_CHANGE_SOURCE", "local_catalog_store")


def _safe_history_name(record_id: str) -> str:
    """Normalize a record identifier into a filesystem-safe history filename.

    Args:
        record_id: Catalog record identifier to sanitize.

    Returns:
        A filesystem-safe base filename for the record history log.
    """

    return re.sub(r"[^A-Za-z0-9_.-]+", "_", record_id).strip("._") or "record"
