"""Build one sorted metadata report envelope from an existing object inventory."""

from __future__ import annotations

import typing as _typing

from map.ingestion.metadata_set_validation import (
    build_sorted_set_validation as _build_sorted_set_validation,
)
from map.ingestion.s3_media_objects import S3MediaObject as _S3MediaObject
from map.ingestion.sorted_metadata_report_assembly import (
    build_sorted_set_records as _build_sorted_set_records,
)
from map.ingestion.sorted_metadata_report_merge import (
    merge_sorted_metadata_report_payloads as _merge_sorted_metadata_report_payloads,
)

if _typing.TYPE_CHECKING:
    from map.ingestion.embedded_gps import EmbeddedGpsBatchLoader, EmbeddedGpsLoader
    from map.ingestion.extractor_execution_contracts import ExtractorRunner, RasterioReader
    from map.ingestion.metadata_file_contracts import SidecarLoader
    from map.ingestion.metadata_report_options import MetadataReportOptions
    from map.ingestion.spatial_boundary_source import SpatialBoundarySnapshot


def build_sorted_metadata_report_from_objects(
    config: MetadataReportOptions,
    bucket: str,
    sorted_prefix: str,
    objects: _typing.Sequence[_S3MediaObject],
    *,
    sidecar_loader: SidecarLoader | None,
    embedded_gps_loader: EmbeddedGpsLoader | None,
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None,
    boundary_snapshot: SpatialBoundarySnapshot | None,
    extractor_runner: ExtractorRunner | None,
    rasterio_reader: RasterioReader | None,
) -> dict[str, _typing.Any]:
    """Build a report payload from already listed sorted objects.

    Sorted validation keeps its path-versus-evidence checks, but set assembly intentionally
    uses the same current intake builder as the unsorted report. This keeps classification,
    sidecar pairing, embedded-GPS handling, split candidates, capture geometry, and I360
    grouping on one runtime path.

    Args:
        config: Sorted metadata report options.
        bucket: Source object bucket.
        sorted_prefix: Normalized sorted-media prefix.
        objects: Already listed sorted-media objects.
        sidecar_loader: Optional text-sidecar loader.
        embedded_gps_loader: Optional single-file embedded-GPS loader.
        embedded_gps_batch_loader: Optional batch embedded-GPS loader.
        boundary_snapshot: Optional typed boundary source snapshot for spatial assignment.
        extractor_runner: Optional external extractor runner.
        rasterio_reader: Optional Rasterio reader.

    Returns:
        Standard sorted metadata report envelope.
    """

    set_records = _build_sorted_set_records(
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
    files = [
        file_record
        for set_record in set_records
        for file_record in set_record.get("files", [])
    ]
    set_metadata_by_parent = {
        str(set_record["relative_set_path"]): dict(set_record.get("extracted_metadata") or {})
        for set_record in set_records
    }
    set_validation = _build_sorted_set_validation(
        bucket,
        files,
        sorted_prefix=sorted_prefix,
        set_metadata_by_parent=set_metadata_by_parent,
    )
    return _merge_sorted_metadata_report_payloads(
        [{"files": files, "set_validation": set_validation}],
        bucket=bucket,
        sorted_prefix=sorted_prefix,
        uri=config.uri,
    )


__all__ = ["build_sorted_metadata_report_from_objects"]
