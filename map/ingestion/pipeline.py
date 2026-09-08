"""Register, process, and publish map datasets.

Processing and publication share timestamp, validation, catalog-write, and STAC
refresh policy. Products are saved before the dataset becomes derived. Publication
audit events follow the STAC refresh and retain the original dataset state.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, cast

from map.ingestion.catalog_backends import CatalogBackend
from map.ingestion.dataset_contracts import DatasetRecord, validate_dataset_record
from map.ingestion.prefixes import dataset_storage_prefix
from map.ingestion.stac import search_feature_collection
from map.ingestion.stac_query import CatalogSearchQuery
from map.ingestion.stac_collections import (
    initial_stac_collections,
    stac_collection_id,
)
from map.ingestion.stac_items import dataset_to_stac_item
from scripts.json_helpers import load_json_object
from scripts.time_helpers import utc_now_iso


def load_metadata(path: str | Path) -> dict[str, Any]:
    """Load an object-shaped dataset metadata JSON file.

    Args:
        path: Dataset metadata file to read.

    Returns:
        Parsed metadata object.

    Raises:
        OSError: If the metadata file cannot be read.
        ValueError: If the JSON payload is not an object.
    """

    return load_json_object(Path(path))


def register_dataset(metadata: Mapping[str, Any], store: CatalogBackend) -> DatasetRecord:
    """Validate and register a dataset in the local catalog store."""

    record = validate_dataset_record(metadata)
    enriched = dict(record.to_dict())
    enriched.setdefault("ihv_storage_prefix", dataset_storage_prefix(record))
    enriched.setdefault("stac_collection_id", stac_collection_id(record))
    enriched.setdefault("stac_item_id", record.dataset_id)
    saved_record = validate_dataset_record(enriched)
    store.dataset_writes.save(saved_record)
    _write_stac_snapshot(store, saved_record)
    return saved_record


def attach_asset(
    store: CatalogBackend,
    dataset_id: str,
    *,
    asset_uri: str,
    role: str,
    asset_id: str | None = None,
) -> dict[str, Any]:
    """Attach asset metadata and refresh the owning dataset's STAC snapshot.

    Args:
        store: Catalog backend providing direct query, write, and STAC owners.
        dataset_id: Registered dataset that owns the asset.
        asset_uri: Storage URI for the source or derived asset.
        role: Asset role recorded in the catalog and STAC item.
        asset_id: Optional stable identifier; one is derived from the role and URI when absent.

    Returns:
        Persisted asset payload.

    Raises:
        FileNotFoundError: If ``dataset_id`` has not been registered.
    """

    record = store.dataset_queries.load(dataset_id)
    asset = {
        "asset_id": asset_id or _asset_id(role, asset_uri),
        "dataset_id": dataset_id,
        "role": role,
        "asset_uri": asset_uri,
        "created_at": utc_now_iso(timespec="seconds"),
    }
    store.related_record_writes.save(record.dataset_id, asset, kind="asset")
    _write_stac_snapshot(store, record)
    return asset


def process_dataset(
    store: CatalogBackend,
    dataset_id: str,
    *,
    product_name: str,
    asset_uri: str | None = None,
) -> dict[str, Any]:
    """Record a processed product and move its dataset to ``derived`` state.

    Args:
        store: Catalog backend providing direct query, write, and STAC owners.
        dataset_id: Registered dataset that owns the product.
        product_name: Stable processed-product name.
        asset_uri: Optional product storage URI; the canonical prefix is used when absent.

    Returns:
        Persisted processed-product payload.

    Raises:
        FileNotFoundError: If ``dataset_id`` has not been registered.
    """

    record = store.dataset_queries.load(dataset_id)
    product = {
        "dataset_id": dataset_id,
        "product_name": product_name,
        "asset_uri": asset_uri or dataset_storage_prefix(record, product_name=product_name),
        "created_at": utc_now_iso(timespec="seconds"),
    }
    store.related_record_writes.save(dataset_id, product, kind="product")
    _update_processing_state(store, record, "derived")
    return product


def publish_dataset(store: CatalogBackend, dataset_id: str) -> DatasetRecord:
    """Publish a dataset, refresh its STAC snapshot, and audit the previous state.

    Catalog and snapshot failures propagate before the publication audit event.
    Writes that completed before a failure are not rolled back.
    """

    record = store.dataset_queries.load(dataset_id)
    published = _update_processing_state(store, record, "published")
    store.audit.write_event(
        "dataset_published",
        dataset_id,
        published.to_dict(),
        previous_state=record.to_dict(),
        record_type="dataset",
        record_id=dataset_id,
    )
    return published


def _update_processing_state(
    store: CatalogBackend, record: DatasetRecord, state: str
) -> DatasetRecord:
    """Save a validated state change and refresh its STAC snapshot.

    Both timestamps use the same UTC value. The input record stays unchanged,
    so callers can retain it as the previous state for audit events. Storage
    and snapshot errors propagate before the caller performs any later work.
    """

    updated = record.to_dict()
    updated["processing_state"] = state
    processed_at = utc_now_iso(timespec="seconds")
    updated["updated_at"] = processed_at
    updated["processed_date"] = processed_at
    updated_record = validate_dataset_record(updated)
    store.dataset_writes.update(updated_record)
    _write_stac_snapshot(store, updated_record)
    return updated_record


def search_datasets(
    store: CatalogBackend,
    query: CatalogSearchQuery | Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Search registered datasets and return a STAC FeatureCollection."""

    return search_feature_collection(store.dataset_queries.list(), query)


def _write_stac_snapshot(store: CatalogBackend, record: DatasetRecord) -> None:
    """Refresh the local STAC snapshot for a dataset record.

    Args:
        store: Catalog store used to persist the collections and item snapshot.
        record: Dataset record whose STAC item should be rewritten.
    """

    collections = cast(list[Mapping[str, Any]], initial_stac_collections())
    store.stac.save_collections(collections)
    store.stac.save_item(
        dataset_to_stac_item(
            record,
            attached_assets=store.related_record_queries.load(record.dataset_id, kind="asset"),
            products=store.related_record_queries.load(record.dataset_id, kind="product"),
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
