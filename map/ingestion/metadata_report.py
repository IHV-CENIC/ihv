"""Build a fresh full sorted-media metadata report from S3 object inventory.

Per-set cache routing and merging live in ``map.ingestion.sorted_metadata_report_fanout``;
object-to-envelope assembly lives in ``map.ingestion.sorted_metadata_report_builder``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from map.ingestion.metadata_file_contracts import (
    SidecarLoader as _SidecarLoader,
)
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
    list_sorted_metadata_objects as _list_sorted_metadata_objects,
    sorted_metadata_report_source as _sorted_metadata_report_source,
)

if TYPE_CHECKING:
    from map.ingestion.embedded_gps import EmbeddedGpsBatchLoader, EmbeddedGpsLoader
    from map.ingestion.extractor_execution_contracts import ExtractorRunner, RasterioReader
    from map.ingestion.spatial_kml import BlockPolygons


def build_sorted_media_metadata_report(
    options: _MetadataReportOptions | None = None,
    *,
    object_lister: _S3ObjectLister | None = None,
    sidecar_loader: _SidecarLoader | None = None,
    embedded_gps_loader: EmbeddedGpsLoader | None = None,
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None = None,
    block_polygons: BlockPolygons | None = None,
    extractor_runner: ExtractorRunner | None = None,
    rasterio_reader: RasterioReader | None = None,
) -> dict[str, Any]:
    """Build a fresh report from sorted S3 files without reusing sorter reports.

    Args:
        options: Optional report configuration.
        object_lister: Injectable S3 object lister for tests.
        sidecar_loader: Injectable text-sidecar loader for tests.
        embedded_gps_loader: Injectable single-file embedded-GPS loader for tests.
        embedded_gps_batch_loader: Injectable batch embedded-GPS loader for tests.
        block_polygons: Optional block polygons for spatial assignment.
        extractor_runner: Injectable external extractor runner for tests.
        rasterio_reader: Injectable Rasterio reader for tests.

    Returns:
        A report payload containing source metadata, summary counts, and per-file records.
    """

    config = options or _MetadataReportOptions()
    bucket, sorted_prefix = _sorted_metadata_report_source(config)
    objects = _list_sorted_metadata_objects(
        bucket,
        sorted_prefix,
        config=config,
        object_lister=object_lister,
        list_prefix=sorted_prefix,
    )
    boundary_snapshot = _load_spatial_boundary_snapshot(
        config.boundary_source,
        block_polygons=block_polygons,
    )
    return _build_sorted_metadata_report_from_objects(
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


__all__ = ["build_sorted_media_metadata_report"]
