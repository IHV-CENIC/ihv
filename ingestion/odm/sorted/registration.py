"""Register verified sorted ODM source and COG records.

This module owns public-COG validation, spatial metadata hydration, and catalog
registration for a planned report. Planning lives in
:mod:`ingestion.odm.sorted.planning`.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ingestion.workflows.pipeline import register_dataset
from ingestion.odm.sorted.publication import (
    PublicAssetProbe as _PublicAssetProbe,
    PublicSpatialMetadataResolver as _PublicSpatialMetadataResolver,
    hydrate_missing_spatial_metadata as _hydrate_missing_spatial_metadata,
    public_asset_is_available as _public_asset_is_available,
    public_cog_spatial_metadata as _public_cog_spatial_metadata,
)
from ingestion.workflows.stac_registrar import register_report_stac_items
from ingestion.contracts.report_sets import report_source_bucket
from common.values.summary_values import sorted_string_counts
from common.io.json_helpers import load_json_object
from common.values.text_values import stripped_text as _stripped_text
from common.s3.uri import is_s3_uri, parse_s3_uri
from ingestion.catalog.source_folders import relocated_input, source_folder_uris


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
    source_sets = list(prepared_report.get("sets", []))
    virtual_ids = {
        _stripped_text(product.get("source_set_id"))
        for product in prepared_report.get("orthomosaic_products", [])
        if isinstance(product, Mapping)
        and product.get("derived_from") != [product.get("source_set_id")]
    }
    reused_ids = _bind_cataloged_physical_sources(prepared_report, store, virtual_ids)
    physical_sets = [
        item
        for item in source_sets
        if isinstance(item, Mapping)
        and _stripped_text(item.get("set_id")) not in reused_ids
        and _is_physical_source_set(item, virtual_ids)
    ]
    skipped_sources = [
        {
            "set_id": _stripped_text(item.get("set_id")),
            "reason": (
                "cataloged_physical_source"
                if _stripped_text(item.get("set_id")) in reused_ids
                else "virtual_group_source"
            ),
        }
        for item in source_sets
        if isinstance(item, Mapping)
        and (
            _stripped_text(item.get("set_id")) in reused_ids
            or not _is_physical_source_set(item, virtual_ids)
        )
    ]
    source_report = dict(prepared_report)
    source_report["sets"] = physical_sets
    source_result = register_report_stac_items(source_report, store, report_uri=report_uri)
    if skipped_sources:
        source_result["skipped_sets"].extend(skipped_sources)
        summary = source_result["summary"]
        summary["selected_set_count"] = len(source_sets)
        summary["skipped_set_count"] = len(source_result["skipped_sets"])
        summary["by_skip_reason"] = sorted_string_counts(
            item["reason"] for item in source_result["skipped_sets"]
        )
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
        metadata = _derived_dataset_metadata(product, report_uri)
        _resolve_cataloged_sources(
            metadata,
            store,
            bucket=report_source_bucket(prepared_report),
            source_sets=source_sets,
        )
        record = register_dataset(metadata, store)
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
            "capture_path",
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
    processing_metadata = metadata.get("processing_metadata")
    if not isinstance(processing_metadata, Mapping):
        processing_metadata = {}
    metadata["processing_metadata"] = {
        **processing_metadata,
        "absolute_accuracy_status": "unverified",
    }
    # A rerun product registers unlisted until we promote it.
    if "stac_listed" in product:
        metadata["stac_listed"] = product["stac_listed"]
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


def _bind_cataloged_physical_sources(
    report: dict[str, Any], store: Any, virtual_ids: set[str]
) -> set[str]:
    """Reuse exact physical source records before any source or product writes.

    Cached plans can carry a routing ID that differs from the catalog's source ID. Preserve
    that routing ID and output paths while binding product lineage through source_inputs.
    Already-cataloged sources, including same-ID sources, are never rewritten by this path.
    """

    bucket = report_source_bucket(report)
    if not bucket:
        return set()
    sources: dict[tuple[str, str], list[Any]] = {}
    for source in store.dataset_queries.list():
        for uri in source_folder_uris(source.data):
            sources.setdefault((source.asset_class, uri), []).append(source)
    reused_ids: set[str] = set()
    for item in report.get("sets", []):
        if not isinstance(item, dict) or not _is_physical_source_set(item, virtual_ids):
            continue
        prefix = _source_set_prefix(item)
        if not prefix:
            continue
        uri = f"s3://{bucket}/{prefix}"
        matches = sources.get((_stripped_text(item.get("asset_class")), uri), [])
        if len(matches) > 1:
            raise ValueError(
                f"published ODM source prefix has {len(matches)} catalog records: {uri}"
            )
        if not matches:
            continue
        set_id = _stripped_text(item.get("set_id"))
        extracted = dict(item.get("extracted_metadata") or {})
        prior_inputs = extracted.get("source_inputs") or []
        source_input = {
            **(dict(prior_inputs[0]) if prior_inputs else {}),
            "dataset_id": matches[0].dataset_id,
            "set_prefix": prefix,
        }
        extracted["source_inputs"] = [source_input]
        item["extracted_metadata"] = extracted
        for product in report.get("orthomosaic_products", []):
            if not isinstance(product, dict) or product.get("source_set_id") != set_id:
                continue
            if product.get("derived_from") != [set_id]:
                raise ValueError("published ODM source inputs do not match lineage")
            if product.get("source_asset_class") != item.get("asset_class"):
                raise ValueError("published ODM source asset class does not match product")
            product["derived_from"] = [matches[0].dataset_id]
            product["source_metadata"] = {
                **dict(product.get("source_metadata") or {}),
                "source_inputs": [copy.deepcopy(source_input)],
            }
        reused_ids.add(set_id)
    return reused_ids


def _is_physical_source_set(item: Mapping[str, Any], virtual_ids: set[str]) -> bool:
    """Accept a set only when it names its own physical capture prefix."""

    set_id = _stripped_text(item.get("set_id"))
    if set_id in virtual_ids:
        return False
    extracted = item.get("extracted_metadata")
    inputs = extracted.get("source_inputs") if isinstance(extracted, Mapping) else None
    if not inputs:
        return True
    if not isinstance(inputs, list) or len(inputs) != 1 or not isinstance(inputs[0], Mapping):
        return False
    return _stripped_text(inputs[0].get("dataset_id")) == set_id and _stripped_text(
        inputs[0].get("set_prefix")
    ).rstrip("/") == _source_set_prefix(item)


def _resolve_cataloged_sources(
    metadata: dict[str, Any], store: Any, *, bucket: str, source_sets: list[Any]
) -> None:
    """Bind each published product input to one source at its physical S3 path."""

    derived_from = metadata.get("derived_from")
    if not isinstance(derived_from, list) or not derived_from:
        raise ValueError("published ODM product has no source lineage")
    source_metadata = metadata.get("source_metadata")
    inputs = (
        source_metadata.get("source_inputs") if isinstance(source_metadata, dict) else None
    )
    if inputs:
        if not isinstance(inputs, list) or len(inputs) != len(derived_from) or not bucket:
            raise ValueError("published ODM source inputs do not match lineage")
        sources_by_uri: dict[str, list[Any]] = {}
        for source in store.dataset_queries.list():
            if source.asset_class == metadata.get("source_asset_class"):
                for uri in source_folder_uris(source.data):
                    sources_by_uri.setdefault(uri, []).append(source)
        for index, item in enumerate(inputs):
            if not isinstance(item, Mapping) or item.get("dataset_id") != derived_from[index]:
                raise ValueError("published ODM source inputs do not match lineage")
            prefix = _stripped_text(item.get("set_prefix")).strip("/")
            if not prefix:
                raise ValueError("published ODM source input has no physical prefix")
            uri = f"s3://{bucket}/{prefix}"
            matches = sources_by_uri.get(uri, [])
            if len(matches) != 1:
                raise ValueError(
                    f"published ODM source prefix has {len(matches)} catalog records: {uri}"
                )
            derived_from[index] = matches[0].dataset_id
            updated_input = dict(item)
            updated_input["dataset_id"] = matches[0].dataset_id
            # A map read from a moved folder names where the files are now.
            updated_input.update(
                relocated_input(matches[0].data, str(item["set_prefix"]), bucket=bucket)
            )
            inputs[index] = updated_input
        if len(set(derived_from)) != len(derived_from):
            raise ValueError("published ODM lineage repeats a physical source")
        return

    source_id = _stripped_text(derived_from[0])
    if len(derived_from) != 1 or source_id != _stripped_text(metadata.get("source_set_id")):
        raise ValueError("published ODM product has no physical source inputs")
    source = store.dataset_queries.load(source_id)
    if source.asset_class != metadata.get("source_asset_class"):
        raise ValueError("published ODM source asset class does not match product")
    set_rows = [
        item
        for item in source_sets
        if isinstance(item, Mapping) and _stripped_text(item.get("set_id")) == source_id
    ]
    if len(set_rows) != 1 or not bucket:
        raise ValueError("published ODM product has no unique physical source set")
    prefix = _source_set_prefix(set_rows[0])
    if f"s3://{bucket}/{prefix}" not in source_folder_uris(source.data):
        raise ValueError("published ODM source record does not match physical prefix")


def _source_set_prefix(item: Mapping[str, Any]) -> str:
    """Return the prepared sorting candidate's destination S3 key."""

    candidate = item.get("sorting_candidate")
    if not isinstance(candidate, Mapping):
        return ""
    prefix = _stripped_text(candidate.get("destination_prefix"))
    if not prefix and is_s3_uri(candidate.get("destination_uri")):
        _, prefix = parse_s3_uri(str(candidate["destination_uri"]))
    return prefix.strip("/")


__all__ = [
    "register_published_sorted_odm_products",
    "register_published_sorted_odm_products_from_path",
]
