"""Register, process, and publish map datasets.

Processing and publication share timestamp, validation, catalog-write, and STAC
refresh policy. Products are saved before the dataset becomes derived. Publication
audit events follow the STAC refresh and retain the original dataset state.
"""

from __future__ import annotations

import math
from pathlib import Path
import re
from typing import Any, Mapping, cast
from urllib.parse import unquote, urlsplit

from ingestion.catalog.catalog_backends import CatalogBackend
from ingestion.catalog.dataset_contracts import DatasetRecord, validate_dataset_record
from ingestion.storage.prefixes import dataset_storage_prefix
from ingestion.catalog.stac.search import search_feature_collection
from ingestion.catalog.stac.query import CatalogSearchQuery
from ingestion.catalog.stac.collection_definitions import (
    initial_stac_collections,
    stac_collection_id,
)
from ingestion.catalog.stac.items import dataset_to_stac_item
from common.io.json_helpers import load_json_object
from common.values.time_helpers import utc_now_iso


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
    """Validate and register a dataset in the local catalog store.

    A re-registration without ``stac_listed`` keeps the saved value, so it cannot list again a
    dataset that we removed from public STAC.
    """

    record = validate_dataset_record(metadata)
    enriched = dict(record.to_dict())
    if "stac_listed" not in enriched:
        try:
            saved = store.dataset_queries.load(record.dataset_id)
        except FileNotFoundError:
            saved = None
        if saved is not None and "stac_listed" in saved.data:
            enriched["stac_listed"] = saved.stac_listed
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


def attach_boundary_clip(
    store: CatalogBackend,
    dataset_id: str,
    *,
    asset_id: str,
    asset_uri: str,
    public_asset_uri: str,
    coverage: Mapping[str, Any],
) -> dict[str, Any]:
    """Attach a measured boundary clip to one published raster product.

    Args:
        store: Catalog backend that owns the existing product.
        dataset_id: Published full-mosaic dataset ID.
        asset_id: Stable clip asset key, beginning with ``clip-``.
        asset_uri: New immutable S3 clip URI beneath the full mosaic's folder.
        public_asset_uri: HTTPS URL for the same S3 object.
        coverage: Native-pixel report from ``build_boundary_clip_cog``, plus
            caller-supplied full-mosaic identity and boundary snapshot hash.

    Returns:
        Persisted attached asset record. The STAC item keeps its original ID.

    Raises:
        ValueError: If the product, clip identity, coverage, or URL is invalid.
    """

    record = store.dataset_queries.load(dataset_id)
    data = record.to_dict()
    if data["asset_class"] != "derived_raster" or data["processing_state"] != "published":
        raise ValueError("boundary clip requires a published derived raster")
    if str(coverage.get("source_uri") or "") != str(data.get("public_asset_uri") or ""):
        raise ValueError("boundary clip source does not match the full published mosaic")
    source_identity = coverage.get("source_identity")
    if not isinstance(source_identity, Mapping) or not all(
        source_identity.get(field) for field in ("etag", "content_length", "last_modified")
    ):
        raise ValueError("boundary clip requires a pinned source identity")
    boundary_id = str(coverage.get("boundary_id") or "").strip()
    boundary_name = str(coverage.get("boundary_name") or "").strip()
    boundary_type = str(coverage.get("boundary_type") or "").strip()
    revision = str(coverage.get("boundary_snapshot_sha256") or "").strip()
    if (
        not boundary_id
        or not boundary_name
        or boundary_type not in {"vineyard_block", "ugcs_route_boundary"}
        or len(revision) != 64
        or any(character not in "0123456789abcdef" for character in revision)
    ):
        raise ValueError("boundary clip requires a pinned typed boundary")
    inside = coverage.get("inside_pixels")
    valid = coverage.get("valid_pixels")
    fraction = coverage.get("valid_fraction")
    if (
        type(inside) is not int
        or type(valid) is not int
        or inside <= 0
        or valid < 0
        or valid > inside
        or not isinstance(fraction, (int, float))
        or not math.isclose(float(fraction), valid / inside, abs_tol=1e-12)
        or coverage.get("fraction_method")
        != "native_valid_alpha_pixels_over_boundary_center_pixels"
    ):
        raise ValueError("boundary clip requires valid native-pixel coverage")
    if re.fullmatch(r"clip-[a-z0-9]+(?:-[a-z0-9]+)*", asset_id) is None:
        raise ValueError("boundary clip asset ID must use a safe clip- name")
    full_folder = str(data["storage_uri"]).rsplit("/", maxsplit=1)[0]
    if not asset_uri.startswith(f"{full_folder}/clips/") or not asset_uri.endswith(".cog.tif"):
        raise ValueError("boundary clip must be an immutable sibling of the full mosaic")
    parsed_storage = urlsplit(asset_uri)
    parsed_public = urlsplit(public_asset_uri)
    if (
        parsed_storage.scheme != "s3"
        or parsed_public.scheme != "https"
        or not parsed_public.netloc
        or unquote(parsed_public.path) != f"/{parsed_storage.netloc}{parsed_storage.path}"
    ):
        raise ValueError("boundary clip HTTPS URL must name its S3 object")
    asset = {
        "asset_id": asset_id,
        "dataset_id": dataset_id,
        "role": "boundary-clip",
        "asset_uri": asset_uri,
        "public_asset_uri": public_asset_uri,
        "media_type": data["media_type"],
        "boundary_id": boundary_id,
        "boundary_name": boundary_name,
        "boundary_type": boundary_type,
        "boundary_snapshot_sha256": revision,
        "inside_pixels": inside,
        "valid_pixels": valid,
        "valid_fraction": float(fraction),
        "fraction_method": coverage["fraction_method"],
        "source_identity": dict(source_identity),
        "created_at": utc_now_iso(timespec="seconds"),
    }
    attached = store.related_record_queries.load(dataset_id, kind="asset")
    if any(
        item.get("role") == "boundary-clip"
        and item.get("boundary_id") == boundary_id
        and item.get("boundary_type") == boundary_type
        and item.get("asset_id") != asset_id
        for item in attached
    ):
        raise ValueError("a different clip already represents this boundary")
    existing = next(
        (item for item in attached if item.get("asset_id") == asset_id),
        None,
    )
    if existing is not None:
        asset["created_at"] = existing.get("created_at")
        if asset != existing:
            raise ValueError("boundary clip asset ID already names a different object")
    # Reject serialization errors before changing the related-record catalog.
    dataset_to_stac_item(record, attached_assets=[asset])
    store.related_record_writes.save(dataset_id, asset, kind="asset")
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


def update_dataset_record(
    store: CatalogBackend,
    previous: DatasetRecord,
    data: Mapping[str, Any],
    *,
    event: str,
) -> DatasetRecord:
    """Save a changed dataset record, refresh its STAC snapshot, and audit the change.

    Args:
        store: Catalog store that holds the record.
        previous: The record as it was, kept as the previous state in the audit event.
        data: The whole changed record. ``updated_at`` gets the current time.
        event: Audit event name, such as ``dataset_relocated``.

    Returns:
        The validated record as saved.
    """

    changed = dict(data)
    changed["updated_at"] = utc_now_iso(timespec="seconds")
    record = validate_dataset_record(changed)
    store.dataset_writes.update(record)
    _write_stac_snapshot(store, record)
    store.audit.write_event(
        event,
        record.dataset_id,
        record.to_dict(),
        previous_state=previous.to_dict(),
        record_type="dataset",
        record_id=record.dataset_id,
    )
    return record


def set_dataset_listing(
    store: CatalogBackend,
    dataset_id: str,
    *,
    listed: bool,
    changes: Mapping[str, Any],
    event: str,
) -> DatasetRecord:
    """List or unlist one dataset in public STAC. The record always stays.

    A listed record gets its STAC item written. An unlisted record loses its live item, which
    needs an archive copy from ``store.stac.archive_item`` first. The audit keeps the item as
    its previous state.

    Args:
        store: Catalog store that holds the record.
        dataset_id: Dataset to change.
        listed: The new ``stac_listed`` value.
        changes: Other record fields to set, such as ``superseded_by``.
        event: Audit event name, such as ``dataset_superseded``.

    Returns:
        The validated record as saved.

    Raises:
        RuntimeError: If an unlisted record has a live STAC item and no archive copy. The
            record is saved unlisted then, and the live item stays.
    """

    previous = store.dataset_queries.load(dataset_id)
    record = update_dataset_record(
        store, previous, {**previous.data, **changes, "stac_listed": listed}, event=event
    )
    if not listed:
        store.stac.remove_item(record.dataset_id, stac_collection_id(record))
    return record


def search_datasets(
    store: CatalogBackend,
    query: CatalogSearchQuery | Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Search registered datasets and return a STAC FeatureCollection."""

    return search_feature_collection(store.dataset_queries.list(), query)


def _write_stac_snapshot(store: CatalogBackend, record: DatasetRecord) -> None:
    """Refresh the local STAC snapshot for a dataset record.

    A dataset with ``stac_listed: false`` gets no item. The write leaves the catalog as it is.

    Args:
        store: Catalog store used to persist the collections and item snapshot.
        record: Dataset record whose STAC item should be rewritten.
    """

    if not record.stac_listed:
        return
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
