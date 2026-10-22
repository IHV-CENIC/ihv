"""Orchestrate unsorted S3 discovery, set assembly, caching, and report merging."""

from __future__ import annotations

from typing import Any, Mapping, Sequence
from pathlib import Path as _Path

from common.json_helpers import load_json_object as _load_json_object
from ingestion.glasses_i360_matching import match_glasses_to_i360 as _match_glasses_to_i360

from ingestion.embedded_gps import (
    EmbeddedGpsBatchLoader as _EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader as _EmbeddedGpsLoader,
)
from ingestion.extractor_execution_contracts import (
    ExtractorRunner as _ExtractorRunner,
    RasterioReader as _RasterioReader,
)
from ingestion.metadata_file_contracts import SidecarLoader as _SidecarLoader
from ingestion.s3_media_objects import S3ObjectLister as _S3ObjectLister
from ingestion.spatial_kml import BlockPolygons as _BlockPolygons
from ingestion.spatial_boundary_source import (
    load_spatial_boundary_snapshot as _load_spatial_boundary_snapshot,
)
from ingestion.unsorted_intake_grouping import group_path as _unsorted_group_path
from ingestion.unsorted_intake_inventory import (
    discovered_unsorted_set_paths as _discovered_unsorted_set_paths,
    listed_unsorted_objects as _listed_unsorted_objects,
    set_listing_prefix as _set_listing_prefix,
)
from ingestion.unsorted_intake_options import (
    UnsortedIntakeOptions as _UnsortedIntakeOptions,
)
from ingestion.media_set_record_options import (
    build_media_set_record_options as _build_media_set_record_options,
)
from ingestion.unsorted_intake_report_payload import (
    build_unsorted_intake_report_payload as _build_unsorted_intake_report_payload,
    merge_unsorted_intake_report_payload as _merge_unsorted_intake_report_payload,
)
from ingestion.unsorted_intake_sets import build_set_records as _build_set_records
from ingestion.unsorted_set_report_cache import (
    read_unsorted_set_report_cache as _read_unsorted_set_report_cache,
    unsorted_set_report_cache_path as _unsorted_set_report_cache_path,
    write_unsorted_set_report_cache as _write_unsorted_set_report_cache,
)
from storage.s3_cli import list_s3_objects as _list_s3_objects
from storage.s3_uri import parse_s3_uri as _parse_s3_uri


def build_unsorted_media_intake_report(
    options: _UnsortedIntakeOptions | None = None,
    *,
    object_lister: _S3ObjectLister | None = None,
    sidecar_loader: _SidecarLoader | None = None,
    block_polygons: _BlockPolygons | None = None,
    embedded_gps_loader: _EmbeddedGpsLoader | None = None,
    embedded_gps_batch_loader: _EmbeddedGpsBatchLoader | None = None,
    extractor_runner: _ExtractorRunner | None = None,
    rasterio_reader: _RasterioReader | None = None,
) -> dict[str, Any]:
    """Build an unsorted-media intake manifest from S3 object inventory.

    Args:
        options: Intake scanning, metadata extraction, cache, and destination settings.
        object_lister: Optional replacement for S3 inventory listing.
        sidecar_loader: Optional text-object loader used for SRT, MRK, GPX, and CSV sidecars.
        block_polygons: Preloaded physical-block polygons for tests and local callers.
        embedded_gps_loader: Optional single-file embedded GPS loader.
        embedded_gps_batch_loader: Optional batch embedded GPS loader.
        extractor_runner: Optional process runner for external metadata tools.
        rasterio_reader: Optional Rasterio reader used when recording extractor outputs.

    Returns:
        The serialized unsorted-media report payload.
    """

    config = options or _UnsortedIntakeOptions()
    bucket, prefix = _parse_s3_uri(config.uri)
    unsorted_prefix = prefix.strip("/")
    lister = object_lister or _list_s3_objects
    boundary_snapshot = _load_spatial_boundary_snapshot(
        config.boundary_source,
        block_polygons=block_polygons,
    )
    objects = _listed_unsorted_objects(
        bucket,
        unsorted_prefix,
        endpoint_url=config.endpoint_url,
        processed_copy_report_path=config.processed_copy_report_path,
        lister=lister,
    )
    sets = _build_set_records(
        bucket,
        unsorted_prefix,
        objects,
        options=_build_media_set_record_options(
            config,
            sorted_prefix=config.sorted_prefix,
            max_sets=config.max_sets,
            sidecar_loader=sidecar_loader,
            block_polygons=block_polygons,
            boundary_snapshot=boundary_snapshot,
            embedded_gps_loader=embedded_gps_loader,
            embedded_gps_batch_loader=embedded_gps_batch_loader,
            extractor_runner=extractor_runner,
            rasterio_reader=rasterio_reader,
        ),
    )
    sets = _match_glasses(sets, config, block_polygons=block_polygons)
    return _build_unsorted_intake_report_payload(
        bucket,
        unsorted_prefix,
        config.uri,
        objects,
        sets,
    )


def discover_unsorted_media_intake_sets(
    options: _UnsortedIntakeOptions | None = None,
    *,
    object_lister: _S3ObjectLister | None = None,
) -> list[str]:
    """Discover grouped unsorted media set paths without extracting metadata.

    Args:
        options: Intake source, filtering, and set-limit settings.
        object_lister: Optional replacement for S3 inventory listing.

    Returns:
        Relative set paths in deterministic discovery order.
    """

    config = options or _UnsortedIntakeOptions()
    bucket, prefix = _parse_s3_uri(config.uri)
    unsorted_prefix = prefix.strip("/")
    objects = _listed_unsorted_objects(
        bucket,
        unsorted_prefix,
        endpoint_url=config.endpoint_url,
        processed_copy_report_path=config.processed_copy_report_path,
        lister=object_lister or _list_s3_objects,
    )
    return _discovered_unsorted_set_paths(objects, max_sets=config.max_sets)


def build_unsorted_media_intake_report_for_set(
    relative_set_path: str,
    options: _UnsortedIntakeOptions | None = None,
    *,
    object_lister: _S3ObjectLister | None = None,
    sidecar_loader: _SidecarLoader | None = None,
    block_polygons: _BlockPolygons | None = None,
    embedded_gps_loader: _EmbeddedGpsLoader | None = None,
    embedded_gps_batch_loader: _EmbeddedGpsBatchLoader | None = None,
    extractor_runner: _ExtractorRunner | None = None,
    rasterio_reader: _RasterioReader | None = None,
) -> dict[str, Any]:
    """Build an unsorted intake report containing one grouped media set.

    Args:
        relative_set_path: Group path relative to the configured unsorted prefix.
        options: Intake scanning, extraction, cache, and destination settings.
        object_lister: Optional replacement for S3 inventory listing.
        sidecar_loader: Optional text-object loader used for sidecar metadata.
        block_polygons: Preloaded block polygons for spatial assignment.
        embedded_gps_loader: Optional single-file embedded GPS loader.
        embedded_gps_batch_loader: Optional batch embedded GPS loader.
        extractor_runner: Optional process runner for external metadata tools.
        rasterio_reader: Optional Rasterio reader used when recording extractor outputs.

    Returns:
        A standard unsorted-media report payload scoped to the requested set.
    """

    config = options or _UnsortedIntakeOptions()
    bucket, prefix = _parse_s3_uri(config.uri)
    unsorted_prefix = prefix.strip("/")
    lister = object_lister or _list_s3_objects
    objects = _listed_unsorted_objects(
        bucket,
        _set_listing_prefix(unsorted_prefix, relative_set_path),
        endpoint_url=config.endpoint_url,
        processed_copy_report_path=config.processed_copy_report_path,
        lister=lister,
        sorted_prefix=unsorted_prefix,
    )
    set_objects = [
        item
        for item in objects
        if _unsorted_group_path(item.relative_path) == relative_set_path
    ]
    boundary_snapshot = _load_spatial_boundary_snapshot(
        config.boundary_source,
        block_polygons=block_polygons,
    )
    cache_path = _unsorted_set_report_cache_path(
        config,
        relative_set_path,
        set_objects,
        boundary_revision=boundary_snapshot.revision if boundary_snapshot else None,
    )
    cached_report = _read_unsorted_set_report_cache(cache_path)
    if cached_report is not None:
        return cached_report
    sets = _build_set_records(
        bucket,
        unsorted_prefix,
        set_objects,
        options=_build_media_set_record_options(
            config,
            sorted_prefix=config.sorted_prefix,
            max_sets=None,
            sidecar_loader=sidecar_loader,
            block_polygons=block_polygons,
            boundary_snapshot=boundary_snapshot,
            embedded_gps_loader=embedded_gps_loader,
            embedded_gps_batch_loader=embedded_gps_batch_loader,
            extractor_runner=extractor_runner,
            rasterio_reader=rasterio_reader,
        ),
    )
    report = _build_unsorted_intake_report_payload(
        bucket,
        unsorted_prefix,
        config.uri,
        set_objects,
        sets,
    )
    _write_unsorted_set_report_cache(cache_path, report)
    return report


def merge_unsorted_media_intake_reports(
    reports: Sequence[Mapping[str, Any]],
    options: _UnsortedIntakeOptions | None = None,
) -> dict[str, Any]:
    """Merge per-set unsorted intake reports into the standard report shape.

    Args:
        reports: Per-set report payloads from one source root.
        options: Intake source settings recorded in the merged envelope.

    Returns:
        A normalized unsorted-intake report containing all supplied set records.
    """

    config = options or _UnsortedIntakeOptions()
    bucket, prefix = _parse_s3_uri(config.uri)
    unsorted_prefix = prefix.strip("/")
    sets = {
        str(s["relative_set_path"]): s for report in reports for s in report.get("sets", [])
    }
    matched = _match_glasses(list(sets.values()), config)
    return _merge_unsorted_intake_report_payload(
        bucket,
        unsorted_prefix,
        config.uri,
        [{"sets": matched}],
    )


__all__ = [
    "build_unsorted_media_intake_report",
    "build_unsorted_media_intake_report_for_set",
    "discover_unsorted_media_intake_sets",
    "merge_unsorted_media_intake_reports",
]


def _match_glasses(
    sets: Sequence[Mapping[str, Any]],
    config: _UnsortedIntakeOptions,
    *,
    block_polygons: _BlockPolygons | None = None,
) -> list[dict[str, Any]]:
    """Apply cross-source inference only after complete set collection."""

    if not any(s.get("sorting_candidate", {}).get("source") == "glasses" for s in sets):
        return [dict(s) for s in sets]
    reference_files = []
    if config.i360_reference_report_path:
        reference = _load_json_object(_Path(config.i360_reference_report_path))
        reference_files = reference.get("files", [])
        reference_files += [f for s in reference.get("sets", []) for f in s.get("files", [])]
    return _match_glasses_to_i360(
        sets,
        options=_build_media_set_record_options(
            config,
            sorted_prefix=config.sorted_prefix,
            max_sets=None,
            block_polygons=block_polygons,
        ),
        reference_files=reference_files,
    )
