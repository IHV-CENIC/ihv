"""Register, process, and publish map datasets."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, cast

from map.ingestion.classifier import classify_sorted_media_set
from map.ingestion.contracts import DatasetRecord, utc_timestamp, validate_dataset_record
from map.ingestion.prefixes import dataset_storage_prefix
from map.ingestion.s3_scanner import (
    DEFAULT_SORTED_MEDIA_URI,
    ObjectLister,
    scan_sorted_media,
)
from map.ingestion.sorted_paths import dataset_metadata_from_sorted_set
from map.ingestion.stac import search_feature_collection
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


def register_sorted_media_scan(
    store: CatalogStore,
    *,
    uri: str = DEFAULT_SORTED_MEDIA_URI,
    endpoint_url: str | None = None,
    max_sets: int | None = None,
    sample_limit: int = 25,
    object_lister: ObjectLister | None = None,
) -> dict[str, Any]:
    """Scan sorted S3 media and batch-register discovered media-set groups."""

    scan = scan_sorted_media(
        uri,
        endpoint_url=endpoint_url,
        object_lister=object_lister,
        sample_limit=sample_limit,
    )
    selected_sets = scan.sets[:max_sets] if max_sets is not None else scan.sets
    registered: list[str] = []
    review_needed: list[str] = []
    duplicate_skipped: list[str] = []
    existing_by_source_path = _existing_datasets_by_source_path(store)
    for media_set in selected_sets:
        classification = classify_sorted_media_set(media_set)
        metadata = dataset_metadata_from_sorted_set(
            media_set,
            asset_class=classification.asset_class,
            modality=classification.modality,
        )
        source_identity = _source_identity(metadata)
        existing = existing_by_source_path.get(source_identity)
        if existing is not None:
            duplicate_skipped.append(existing.dataset_id)
            store.write_event(
                "dataset_duplicate_skipped",
                existing.dataset_id,
                {
                    "dataset_id": existing.dataset_id,
                    "source_identity": source_identity,
                    "incoming_set_prefix": media_set.set_prefix,
                    "reason": "source identity already registered",
                },
                record_type="dataset",
                record_id=existing.dataset_id,
            )
            continue
        metadata["classification_confidence"] = classification.confidence
        if classification.confidence == "needs_review":
            _append_review_notes(metadata, classification.reasons)
            metadata["processing_state"] = "needs_review"
        record = register_dataset(metadata, store)
        registered.append(record.dataset_id)
        if source_identity:
            existing_by_source_path[source_identity] = record
        if record.processing_state == "needs_review":
            review_needed.append(record.dataset_id)
    return {
        "source": scan.to_dict(set_limit=0),
        "selected_set_count": len(selected_sets),
        "registered_count": len(registered),
        "review_needed_count": len(review_needed),
        "duplicate_skipped_count": len(duplicate_skipped),
        "registered_dataset_ids": registered,
        "review_needed_dataset_ids": review_needed,
        "duplicate_skipped_dataset_ids": duplicate_skipped,
    }


def _existing_datasets_by_source_path(store: CatalogStore) -> dict[str, DatasetRecord]:
    """Index already registered datasets by source path for duplicate detection."""

    return {
        source_identity: record
        for record in store.list_datasets()
        for source_identity in [_source_identity(record.data)]
        if source_identity
    }


def _source_identity(metadata: Mapping[str, Any]) -> str:
    """Return the stable source identity used to detect repeated registrations."""

    return str(metadata.get("source_path") or metadata.get("storage_uri") or "").strip()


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


def _append_review_notes(metadata: dict[str, Any], reasons: tuple[str, ...]) -> None:
    """Append classification review reasons onto the metadata review-notes field.

    Args:
        metadata: Mutable dataset metadata payload being prepared for registration.
        reasons: Review reasons that should be appended when present.
    """

    note_parts = [
        part.strip()
        for part in str(metadata.get("review_notes") or "").split(";")
        if part.strip()
    ]
    for reason in reasons:
        reason_text = str(reason).strip()
        if reason_text and reason_text not in note_parts:
            note_parts.append(reason_text)
    if note_parts:
        metadata["review_notes"] = "; ".join(note_parts)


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
