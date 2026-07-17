"""Register, process, and publish map datasets."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, cast

from map.ingestion.dataset_contracts import DatasetRecord, validate_dataset_record
from map.ingestion.prefixes import dataset_storage_prefix
from map.ingestion.stac import search_feature_collection
from map.ingestion.validation import utc_timestamp
from map.ingestion.stac_query import CatalogSearchQuery
from map.ingestion.stac_serialization import (
    dataset_to_stac_item,
    initial_stac_collections,
    stac_collection_id,
)
from map.ingestion.store import CatalogStore


def load_metadata(path: str | Path) -> dict[str, Any]:
    """Load a dataset metadata JSON file."""

    with Path(path).open("r", encoding="utf-8") as handle:
        return dict(json.load(handle))


def register_dataset(metadata: Mapping[str, Any], store: CatalogStore) -> DatasetRecord:
    """Validate and register a dataset in the local catalog store."""

    record = validate_dataset_record(metadata)
    enriched = dict(record.to_dict())
    enriched.setdefault("ihv_storage_prefix", dataset_storage_prefix(record))
    enriched.setdefault("stac_collection_id", stac_collection_id(record))
    enriched.setdefault("stac_item_id", record.dataset_id)
    saved_record = validate_dataset_record(enriched)
    store.save_dataset(saved_record)
    _write_stac_snapshot(store, saved_record)
    return saved_record


def attach_asset(
    store: CatalogStore,
    dataset_id: str,
    *,
    asset_uri: str,
    role: str,
    asset_id: str | None = None,
) -> dict[str, Any]:
    """Attach source or derived asset metadata to a registered dataset."""

    record = store.load_dataset(dataset_id)
    asset = {
        "asset_id": asset_id or _asset_id(role, asset_uri),
        "dataset_id": dataset_id,
        "role": role,
        "asset_uri": asset_uri,
        "created_at": utc_timestamp(),
    }
    store.save_asset(record.dataset_id, asset)
    _write_stac_snapshot(store, record)
    return asset


def process_dataset(
    store: CatalogStore,
    dataset_id: str,
    *,
    product_name: str,
    asset_uri: str | None = None,
) -> dict[str, Any]:
    """Record a processed product and move the dataset to `derived` state."""

    record = store.load_dataset(dataset_id)
    product = {
        "dataset_id": dataset_id,
        "product_name": product_name,
        "asset_uri": asset_uri or dataset_storage_prefix(record, product_name=product_name),
        "created_at": utc_timestamp(),
    }
    store.save_product(dataset_id, product)
    updated = dict(record.to_dict())
    updated["processing_state"] = "derived"
    processed_at = utc_timestamp()
    updated["updated_at"] = processed_at
    updated["processed_date"] = processed_at
    updated_record = validate_dataset_record(updated)
    store.update_dataset(updated_record)
    _write_stac_snapshot(store, updated_record)
    return product


def publish_dataset(store: CatalogStore, dataset_id: str) -> DatasetRecord:
    """Mark a registered dataset as published for frontend discovery."""

    record = store.load_dataset(dataset_id)
    updated = dict(record.to_dict())
    updated["processing_state"] = "published"
    processed_at = utc_timestamp()
    updated["updated_at"] = processed_at
    updated["processed_date"] = processed_at
    published = validate_dataset_record(updated)
    store.update_dataset(published)
    _write_stac_snapshot(store, published)
    store.write_event(
        "dataset_published",
        dataset_id,
        published.to_dict(),
        previous_state=record.to_dict(),
        record_type="dataset",
        record_id=dataset_id,
    )
    return published


def search_datasets(
    store: CatalogStore,
    query: CatalogSearchQuery | Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Search registered datasets and return a STAC FeatureCollection."""

    return search_feature_collection(store.list_datasets(), query)


def _write_stac_snapshot(store: CatalogStore, record: DatasetRecord) -> None:
    """Refresh the local STAC snapshot for a dataset record.

    Args:
        store: Catalog store used to persist the collections and item snapshot.
        record: Dataset record whose STAC item should be rewritten.
    """

    collections = cast(list[Mapping[str, Any]], initial_stac_collections())
    store.save_stac_collections(collections)
    store.save_stac_item(
        dataset_to_stac_item(
            record,
            attached_assets=store.load_assets(record.dataset_id),
            products=store.load_products(record.dataset_id),
        )
    )


def _asset_id(role: str, asset_uri: str) -> str:
    """Build a stable asset identifier from the asset role and URI tail.

    Args:
        role: Asset role such as ``source`` or ``derived``.
        asset_uri: Asset URI used to derive the trailing filename token.

    Returns:
        A normalized asset identifier suitable for local catalog storage.
    """

    tail = asset_uri.rstrip("/").rsplit("/", maxsplit=1)[-1] or "asset"
    clean_tail = tail.replace(".", "-").replace("_", "-")
    return f"{role}-{clean_tail}"
