"""Build a fresh full sorted-media metadata report from S3 object inventory.

Per-set cache routing and merging live in ``ingestion.sorting.sorted_metadata_report_fanout``;
object-to-envelope assembly lives in ``ingestion.sorting.sorted_metadata_report_assembly``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ingestion.media.media_set_record_options import MediaInspectionReaders
from ingestion.sorting.sorted_metadata_report_options import (
    MetadataReportOptions as _MetadataReportOptions,
)
from ingestion.storage.s3_media_objects import S3ObjectLister as _S3ObjectLister
from ingestion.sorting.sorted_metadata_report_assembly import (
    build_sorted_metadata_report_from_objects as _build_sorted_metadata_report_from_objects,
)
from ingestion.sorting.sorted_metadata_report_inventory import (
    list_sorted_metadata_objects as _list_sorted_metadata_objects,
)
from ingestion.sorting.sorted_metadata_report_inventory import (
    sorted_metadata_report_source as _sorted_metadata_report_source,
)
from ingestion.spatial.spatial_boundary_source import (
    load_spatial_boundary_snapshot as _load_spatial_boundary_snapshot,
)

if TYPE_CHECKING:
    from ingestion.spatial.spatial_kml import BlockPolygons


def build_sorted_media_metadata_report(
    options: _MetadataReportOptions | None = None,
    *,
    object_lister: _S3ObjectLister | None = None,
    readers: MediaInspectionReaders | None = None,
    block_polygons: BlockPolygons | None = None,
) -> dict[str, Any]:
    """Build a fresh report from sorted S3 files without reusing sorter reports.

    Args:
        options: Optional report configuration.
        object_lister: Injectable S3 object lister for tests.
        readers: Optional sidecar, embedded GPS, extractor and Rasterio readers.
        block_polygons: Optional block polygons for spatial assignment.

    Returns:
        A report payload containing source metadata, summary counts, and per-file records.
    """

    readers = readers or MediaInspectionReaders()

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
        readers=readers,
        boundary_snapshot=boundary_snapshot,
    )


__all__ = ["build_sorted_media_metadata_report"]
