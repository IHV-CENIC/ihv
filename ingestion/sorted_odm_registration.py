"""Register verified sorted ODM source and COG records.

This module owns public-COG validation, spatial metadata hydration, and catalog
registration for a planned report. Planning lives in
:mod:`ingestion.sorted_odm_planning`.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ingestion.pipeline import register_dataset
from ingestion.sorted_odm_publication import (
    PublicAssetProbe as _PublicAssetProbe,
    PublicSpatialMetadataResolver as _PublicSpatialMetadataResolver,
    hydrate_missing_spatial_metadata as _hydrate_missing_spatial_metadata,
    public_asset_is_available as _public_asset_is_available,
    public_cog_spatial_metadata as _public_cog_spatial_metadata,
)
from ingestion.stac_registrar import register_report_stac_items
from common.summary_values import sorted_string_counts
from common.json_helpers import load_json_object
from common.text_values import stripped_text as _stripped_text
from storage.s3_uri import is_s3_uri, parse_s3_uri


def register_published_sorted_odm_products(
    report: Mapping[str, Any],
    store: Any,
    *,
    report_uri: str | None = None,
    public_asset_probe: _PublicAssetProbe | None = None,
    public_spatial_metadata_resolver: _PublicSpatialMetadataResolver | None = None,
) -> dict[str, Any]:
    """Register the source set and publicly reachable ODM COG products.

    Args:
        report: Planned sorted ODM report containing source and COG contracts.
        store: Catalog storage backend that receives source and derived records.
        report_uri: Optional report location retained as source provenance.
        public_asset_probe: Optional public-COG reachability predicate.
        public_spatial_metadata_resolver: Optional public-COG spatial metadata reader.

    Returns:
        Source registration details, registered COG IDs, and skipped-product evidence.

    Raises:
        ValueError: If a declared published COG prefix does not contain its S3 object.
    """

    probe = public_asset_probe or _public_asset_is_available
    spatial_resolver = public_spatial_metadata_resolver or _public_cog_spatial_metadata
    prepared_report = copy.deepcopy(dict(report))
    _hydrate_missing_spatial_metadata(prepared_report, probe, spatial_resolver)
    # Check product locations before writing a source record. A bad declared
    # prefix must not leave a partial registration or a fictitious alias.
    for product in prepared_report.get("orthomosaic_products", []):
        if isinstance(product, Mapping):
            public_uri = _stripped_text(product.get("public_asset_uri"))
            dataset_id = _stripped_text(product.get("dataset_id"))
            if public_uri and dataset_id:
                _derived_dataset_metadata(product, report_uri)
    source_result = register_report_stac_items(prepared_report, store, report_uri=report_uri)
    registered: list[str] = []
    skipped: list[dict[str, str]] = []
    for product in prepared_report.get("orthomosaic_products", []):
        if not isinstance(product, Mapping):
            continue
        public_uri = _stripped_text(product.get("public_asset_uri"))
        dataset_id = _stripped_text(product.get("dataset_id"))
        if not public_uri or not dataset_id:
            skipped.append({"dataset_id": dataset_id, "reason": "invalid_product_contract"})
            continue
        if not probe(public_uri):
            skipped.append({"dataset_id": dataset_id, "reason": "published_cog_not_found"})
            continue
        record = register_dataset(_derived_dataset_metadata(product, report_uri), store)
        registered.append(record.dataset_id)

    return {
        "schema_version": 1,
        "source_registration": source_result,
        "registered_orthomosaic_dataset_ids": registered,
        "skipped_orthomosaics": skipped,
        "summary": {
            "registered_orthomosaic_count": len(registered),
            "skipped_orthomosaic_count": len(skipped),
            "by_skip_reason": sorted_string_counts(item["reason"] for item in skipped),
        },
    }


def register_published_sorted_odm_products_from_path(
    report_path: str | Path,
    store: Any,
    *,
    public_asset_probe: _PublicAssetProbe | None = None,
    public_spatial_metadata_resolver: _PublicSpatialMetadataResolver | None = None,
) -> dict[str, Any]:
    """Load a planned report and register its verified source and COG records.

    Args:
        report_path: JSON sorted ODM plan to load and retain as source provenance.
        store: Catalog storage backend that receives source and derived records.
        public_asset_probe: Optional public-COG reachability predicate.
        public_spatial_metadata_resolver: Optional public-COG spatial metadata reader.

    Returns:
        Source registration details, registered COG IDs, and skipped-product evidence.

    Raises:
        OSError: If the planned report cannot be read.
        ValueError: If the report JSON is not an object.
    """

    report_file = Path(report_path)
    report = load_json_object(report_file)
    return register_published_sorted_odm_products(
        report,
        store,
        report_uri=str(report_file),
        public_asset_probe=public_asset_probe,
        public_spatial_metadata_resolver=public_spatial_metadata_resolver,
    )


def _derived_dataset_metadata(
    product: Mapping[str, Any], report_uri: str | None
) -> dict[str, Any]:
    """Return catalog fields for a public orthomosaic COG.

    Raises:
        ValueError: If a declared published COG prefix does not contain its S3 object.
    """

    metadata = {
        key: copy.deepcopy(product.get(key))
        for key in (
            "asset_class",
            "bbox",
            "block_id",
            "route_boundary_id",
            "capture_end",
            "capture_start",
            "dataset_id",
            "derived_from",
            "geometry",
            "media_type",
            "modality",
            "processing_state",
            "processing_metadata",
            "public_asset_uri",
            "source",
            "source_asset_class",
            "source_metadata",
            "source_set_id",
            "storage_uri",
        )
    }
    declared_prefix = _stripped_text(product.get("ihv_storage_prefix"))
    if is_s3_uri(product.get("storage_uri")):
        _, storage_key = parse_s3_uri(str(product["storage_uri"]))
        if storage_key.startswith("IHV/PUBLISHED/") and "/" in storage_key:
            if declared_prefix and not storage_key.startswith(
                declared_prefix.rstrip("/") + "/"
            ):
                raise ValueError("published COG storage URI is outside ihv_storage_prefix")
            metadata["ihv_storage_prefix"] = (
                declared_prefix.rstrip("/") + "/"
                if declared_prefix
                else storage_key.rsplit("/", 1)[0] + "/"
            )
        elif declared_prefix:
            metadata["ihv_storage_prefix"] = declared_prefix
    elif declared_prefix:
        metadata["ihv_storage_prefix"] = declared_prefix
    if report_uri:
        metadata["source_report"] = report_uri
    return metadata


__all__ = [
    "register_published_sorted_odm_products",
    "register_published_sorted_odm_products_from_path",
]
