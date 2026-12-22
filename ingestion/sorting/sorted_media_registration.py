"""Register classified sorted-media sets in a catalog store.

This module owns the S3 scan-to-catalog batch flow. Dataset lifecycle operations remain in
``ingestion.workflows.pipeline``, while this owner handles sorted-set classification, duplicate
detection, review routing, and registration summaries.
"""

from __future__ import annotations

from typing import Any, Mapping

from ingestion.catalog.catalog_backends import CatalogBackend
from ingestion.intake.classifier import classify_sorted_media_set
from ingestion.catalog.dataset_contracts import DatasetRecord
from ingestion.workflows.pipeline import register_dataset
from ingestion.storage.s3_media_objects import S3ObjectLister
from ingestion.storage.s3_scanner import scan_sorted_media
from ingestion.contracts.sorted_media_scan_contracts import DEFAULT_SORTED_MEDIA_URI
from ingestion.storage.sorted_paths import dataset_metadata_from_sorted_set
from ingestion.catalog.source_folders import current_folder_uris


def register_sorted_media_scan(
    store: CatalogBackend,
    *,
    uri: str = DEFAULT_SORTED_MEDIA_URI,
    endpoint_url: str | None = None,
    max_sets: int | None = None,
    sample_limit: int = 25,
    object_lister: S3ObjectLister | None = None,
) -> dict[str, Any]:
    """Scan sorted S3 media and batch-register discovered media-set groups.

    Args:
        store: Catalog store that receives new dataset records and audit events.
        uri: Sorted-media S3 URI to scan.
        endpoint_url: Optional S3-compatible endpoint override.
        max_sets: Optional limit on the number of discovered sets to register.
        sample_limit: Maximum sample keys retained by the underlying S3 scan.
        object_lister: Optional inventory function used by tests or alternate S3 clients.

    Returns:
        A JSON-serializable summary of scanned, registered, review-needed, and duplicate sets.
    """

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
            store.audit.write_event(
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


def _existing_datasets_by_source_path(store: CatalogBackend) -> dict[str, DatasetRecord]:
    """Index already registered datasets by source path for duplicate detection."""

    index: dict[str, DatasetRecord] = {}
    for record in store.dataset_queries.list():
        identities = {_source_identity(record.data)}
        # A relocated capture record owns every folder that holds its files now.
        if record.data.get("relocation"):
            identities.update(u.rstrip("/") + "/" for u in current_folder_uris(record.data))
        index.update((identity, record) for identity in identities if identity)
    return index


def _source_identity(metadata: Mapping[str, Any]) -> str:
    """Return the stable source identity used to detect repeated registrations."""

    return str(metadata.get("source_path") or metadata.get("storage_uri") or "").strip()


def _append_review_notes(metadata: dict[str, Any], reasons: tuple[str, ...]) -> None:
    """Append classification review reasons to mutable registration metadata."""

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


__all__ = ["register_sorted_media_scan"]
