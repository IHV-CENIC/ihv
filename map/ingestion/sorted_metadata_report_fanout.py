"""Discover, cache, build, and merge per-set sorted metadata reports."""

from __future__ import annotations

import typing as _typing

from map.ingestion.metadata_file_contracts import SidecarLoader as _SidecarLoader
from map.ingestion.metadata_report_options import (
    MetadataReportOptions as _MetadataReportOptions,
)
from map.ingestion.s3_media_objects import S3ObjectLister as _S3ObjectLister
from map.ingestion.spatial_boundary_source import (
    load_spatial_boundary_snapshot as _load_spatial_boundary_snapshot,
)
from map.ingestion.sorted_metadata_report_builder import (
    build_sorted_metadata_report_from_objects as _build_sorted_metadata_report_from_objects,
)
from map.ingestion.sorted_metadata_report_inventory import (
    discover_sorted_metadata_set_paths as _discover_sorted_metadata_set_paths,
    list_sorted_metadata_objects as _list_sorted_metadata_objects,
    list_sorted_metadata_set_objects as _list_sorted_metadata_set_objects,
    sorted_metadata_report_source as _sorted_metadata_report_source,
)
from map.ingestion.sorted_metadata_report_merge import (
    merge_sorted_metadata_report_payloads as _merge_sorted_metadata_report_payloads,
)
from map.ingestion.sorted_set_report_cache import (
    cached_sorted_set_metadata_report as _cached_sorted_set_metadata_report,
    write_sorted_set_metadata_report_cache as _write_sorted_set_metadata_report_cache,
)

if _typing.TYPE_CHECKING:
    from map.ingestion.embedded_gps import EmbeddedGpsBatchLoader, EmbeddedGpsLoader
    from map.ingestion.extractor_execution_contracts import ExtractorRunner, RasterioReader
    from map.ingestion.spatial_kml import BlockPolygons


def discover_sorted_media_metadata_sets(
    options: _MetadataReportOptions | None = None,
    *,
    object_lister: _S3ObjectLister | None = None,
) -> list[str]:
    """Return sorted-media set paths that should be processed independently."""

    config = options or _MetadataReportOptions()
    bucket, sorted_prefix = _sorted_metadata_report_source(config)
    objects = _list_sorted_metadata_objects(
        bucket,
        sorted_prefix,
        config=config,
        object_lister=object_lister,
        list_prefix=sorted_prefix,
    )
    return _discover_sorted_metadata_set_paths(objects)


def build_sorted_media_metadata_report_for_set(
    relative_set_path: str,
    options: _MetadataReportOptions | None = None,
    *,
    object_lister: _S3ObjectLister | None = None,
    sidecar_loader: _SidecarLoader | None = None,
    embedded_gps_loader: EmbeddedGpsLoader | None = None,
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None = None,
    block_polygons: BlockPolygons | None = None,
    extractor_runner: ExtractorRunner | None = None,
    rasterio_reader: RasterioReader | None = None,
) -> dict[str, _typing.Any]:
    """Build a sorted-media metadata report for one set parent path.

    Args:
        relative_set_path: Set path relative to the configured sorted prefix.
        options: Optional report configuration.
        object_lister: Injectable S3 object lister for tests.
        sidecar_loader: Injectable text-sidecar loader for tests.
        embedded_gps_loader: Injectable single-file embedded-GPS loader for tests.
        embedded_gps_batch_loader: Injectable batch embedded-GPS loader for tests.
        block_polygons: Optional block polygons for spatial assignment.
        extractor_runner: Injectable external extractor runner for tests.
        rasterio_reader: Injectable Rasterio reader for tests.

    Returns:
        The per-set report payload, optionally loaded from the set cache.

    Raises:
        ValueError: If ``relative_set_path`` is empty after slash normalization.
    """

    config = options or _MetadataReportOptions()
    bucket, sorted_prefix = _sorted_metadata_report_source(config)
    relative_parent, objects = _list_sorted_metadata_set_objects(
        relative_set_path,
        config=config,
        bucket=bucket,
        sorted_prefix=sorted_prefix,
        object_lister=object_lister,
    )
    boundary_snapshot = _load_spatial_boundary_snapshot(
        config.boundary_source,
        block_polygons=block_polygons,
    )
    cached_report = _cached_sorted_set_metadata_report(
        config,
        bucket,
        sorted_prefix,
        relative_parent,
        objects,
        boundary_revision=boundary_snapshot.revision if boundary_snapshot else None,
    )
    if cached_report is not None:
        return cached_report
    report = _build_sorted_metadata_report_from_objects(
        config,
        bucket,
        sorted_prefix,
        objects,
        sidecar_loader=sidecar_loader,
        embedded_gps_loader=embedded_gps_loader,
        embedded_gps_batch_loader=embedded_gps_batch_loader,
        boundary_snapshot=boundary_snapshot,
        extractor_runner=extractor_runner,
        rasterio_reader=rasterio_reader,
    )
    _write_sorted_set_metadata_report_cache(
        config,
        bucket,
        sorted_prefix,
        relative_parent,
        objects,
        report,
        boundary_revision=boundary_snapshot.revision if boundary_snapshot else None,
    )
    return report


def merge_sorted_media_metadata_reports(
    reports: _typing.Iterable[_typing.Mapping[str, _typing.Any]],
    options: _MetadataReportOptions | None = None,
) -> dict[str, _typing.Any]:
    """Merge per-set sorted metadata reports into the standard full-report shape.

    Args:
        reports: Per-set report payloads, in any order.
        options: Optional report configuration for the merged source envelope.

    Returns:
        One full sorted-media report payload.
    """

    config = options or _MetadataReportOptions()
    bucket, sorted_prefix = _sorted_metadata_report_source(config)
    return _merge_sorted_metadata_report_payloads(
        reports,
        bucket=bucket,
        sorted_prefix=sorted_prefix,
        uri=config.uri,
    )


__all__ = [
    "build_sorted_media_metadata_report_for_set",
    "discover_sorted_media_metadata_sets",
    "merge_sorted_media_metadata_reports",
]
